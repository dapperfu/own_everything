// (11 Dec) whatever needs the user's attention can be acted on inside the same platform
// On the board (a scratch dashboard, never :8765): Activity's NEEDS YOU lists only engineering issues the owner can act on; the BOM tab lists those
// first and then the automatic ones as status; opening an issue stays on the page; a same-origin source or the resolved records open in a viewer
// over the page (a real link underneath, so nothing is hidden). Real pointer input for the clicks under test.
//   node v10/study/check_needs_inplace.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { FIXTURES, args, installReader, launch, readPixels, runTests, sleep } from './ux_cdp.mjs';

const { base, board } = args('check_needs_inplace.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const page = await launch();
const { js, click } = page;
async function until(expr, what, ms = 90000) { for (let t = 0; t < ms; t += 400) { if (await js(expr)) return; await sleep(400); } throw Error('Timed out: ' + what); }
async function toBom() {          // (12 Dec: the BOM merged into Manufacturing) Manufacturing on All components, the bill of materials
  await until(`!!document.querySelector('#method-tab-all')`, 'the methods', 60000);
  if (!(await js(`document.getElementById('manufacturing-panel').dataset.method==='all'`))) await pressAt(`document.querySelector('#method-tab-all')`, 'All components');
  await until(`!!document.querySelector('#print-parts table.mfg-table[aria-label="All components"]')`, 'the bill of materials', 90000);
}
async function pressAt(expr, what) {
  const at = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'nearest'});const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await click(at[0], at[1]);
}

const failed = await runTests(page, [          // (11 Dec: its failures decide the exit code; it exited 0 with a failing test, which would have let merge_gate.sh pass)
  ['the timeline is closed when the page opens (its button shows); it opens only when asked', async () => {
    await page.goto(board); await until(`!!window.BoardViewer && BoardViewer.parts && BoardViewer.parts.length`, 'the board loads');
    await sleep(3000);
    const t = await js(`({dock:!document.getElementById('feature-dock').hidden,launch:document.getElementById('feature-launch').getClientRects().length>0})`);
    assert.deepEqual(t, { dock: false, launch: true }, 'closed, its button there: ' + JSON.stringify(t));
  }],
  ['Analysis draws the stress colours on the board (it is not grey)', async () => {
    await js(`BoardViewer.setWs('analysis')`); await sleep(4000); await installReader(page);
    const c = await js(`(()=>{const r=BoardViewer.canvas.getBoundingClientRect();return {w:Math.round(r.width),h:Math.round(r.height)}})()`);
    const px = await readPixels(page, { x: Math.round(c.w * .2), y: Math.round(c.h * .2), w: Math.round(c.w * .6), h: Math.round(c.h * .6) });
    let n = 0, sat = 0; for (let i = 0; i < px.px.length; i += 16) { const r = px.px[i], g = px.px[i + 1], b = px.px[i + 2], mx = Math.max(r, g, b), mn = Math.min(r, g, b); n++; if (mx - mn > 60) sat++; }
    assert.ok(sat / n > 0.01, 'coloured stress pixels on the board: ' + (100 * sat / n).toFixed(2) + ' %');
  }],
  ['orthographic only when the owner turns it on: entering Analysis and framing its loads keep the chosen projection', async () => {
    const ortho = async () => { const at = await js(`(()=>{const r=BoardViewer.canvas.getBoundingClientRect();return [r.x+12,r.y+r.height-12]})()`);
      await js(`(()=>{const c=BoardViewer.canvas;c.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:${at[0]},clientY:${at[1]},button:2}))})()`); await sleep(300);
      const v = await js(`(()=>{const b=document.querySelector('#component-menu [data-cmd=ortho]');return b?b.getAttribute('aria-checked'):null})()`); await page.key('Escape'); await sleep(150); return v; };
    await js(`BoardViewer.setWs('design')`); await sleep(800);
    const before = await ortho();
    if (before === 'true') { await js(`(()=>{const b=document.querySelector('#component-menu [data-cmd=ortho]');if(b)b.click()})()`); }
    await js(`BoardViewer.setWs('analysis')`); await sleep(2500);
    assert.equal(await ortho(), 'false', 'Analysis does not switch to orthographic');
    await js(`BoardViewer.setWs('design')`); await sleep(500);
  }],
  ['NEEDS YOU holds only issues the owner can act on (automatic ones are not theirs to do)', async () => {
    await page.goto(board); await until(`!!window.BoardViewer && BoardViewer.parts && BoardViewer.parts.length`, 'the board loads');
    let data = null;
    for (let t = 0; t < 60 && !(data && Array.isArray(data.items)); t++) { data = await js(`fetch('/p/folding-board/manufacturing/tasks?kit=mine&rear=frame',{cache:'no-store'}).then(r=>r.json()).catch(()=>null)`); if (!(data && Array.isArray(data.items))) await sleep(1500); }
    assert.ok(data && Array.isArray(data.items), 'the board answers with its issues');
    const open = data.items.filter(i => !i.resolution), act = open.filter(i => !i.automatic || String(i.key).startsWith('measurement-') || (i.comparison && i.comparison.rows && i.comparison.rows.length));
    await sleep(4000);
    const shown = await js(`document.querySelectorAll('#activity-needs > details').length`);
    assert.equal(shown, act.length, 'Activity shows ' + shown + ' issues; the owner can act on ' + act.length + ' of ' + open.length + ' open');
    assert.ok(!(await js(`[...document.querySelectorAll('#activity-needs a')].some(a=>/Review all/.test(a.textContent))`)), 'no "Review all ... in the BOM" link out');
  }],
  // (11 Dec evening: too much text above the BOM's component list) above the list only what needs the owner (nothing when nothing does) and one
  // delivery line; the automatic status items folded under one 'Status' line below the list, with the resolved records
  ['BOM: above the list only what needs the owner and one delivery line; the automatic status folded below it; opening one stays on the page; a source opens over the page', async () => {
    await js(`BoardViewer.setWs('manufacturing')`); await toBom();          // (12 Dec: the BOM is merged into Manufacturing: All components)
    await until(`!!document.querySelector('#bom-status > summary') && /Status · [0-9]/.test(document.querySelector('#bom-status > summary').textContent)`, 'the folded status line', 60000);
    const top = await js(`(()=>{const t=document.getElementById('ws-manufacturing').innerText;return {nothing:/Nothing here needs you/.test(t),noAction:/no action needed/.test(t),sentence:/quotes follow it/.test(t),statusInTop:!!document.querySelector('#bom-needs [data-kind=status]')}})()`);
    assert.deepEqual(top, { nothing: false, noAction: false, sentence: false, statusInTop: false }, 'no filler text above the list: ' + JSON.stringify(top));
    if (!(await js(`document.getElementById('bom-status').open`))) await pressAt(`document.querySelector('#bom-status > summary')`, 'the Status line');
    await until(`document.querySelectorAll('#bom-status details').length>0`, 'the status items under it');
    const before = await js(`location.href`);
    await pressAt(`document.querySelector('#bom-status details > summary')`, 'the first issue');
    await sleep(800);
    assert.equal(await js(`location.href`), before, 'opening an issue stays on the page');
    assert.ok(await js(`document.querySelector('#bom-status details').open`), 'it opens in place');
    const key = await js(`(()=>{const d=[...document.querySelectorAll('#bom-status details')].find(d=>[...d.querySelectorAll('.need-links a.btn')].some(a=>new URL(a.href).origin===location.origin));return d?d.dataset.task:null})()`);
    if (key) {
      const sel = `[...document.querySelectorAll('#bom-status details')].find(d=>d.dataset.task===${JSON.stringify(key)})`;
      if (!(await js(`${sel}.open`))) { await pressAt(`${sel}.querySelector('summary')`, 'the issue with a source'); await sleep(800); }
      await pressAt(`[...${sel}.querySelectorAll('.need-links a.btn')].find(a=>new URL(a.href).origin===location.origin)`, 'a same-origin source');
      await until(`!!document.querySelector('dialog.srcview[open] iframe')`, 'the source opens in a viewer over the page', 15000);
      assert.equal(await js(`location.href`), before, 'still on the page');
      await pressAt(`document.querySelector('dialog.srcview[open] .srcview-top button')`, 'the viewer close');
      await until(`!document.querySelector('dialog.srcview')`, 'the viewer closes', 5000);
    }
  }],
  ['ACTIVITY: the second row is the icons (needs you with a red !, 0 shown grey and not clickable, running, done, history); no "Nothing waits" line', async () => {
    await js(`BoardViewer.side.open(true,true);BoardViewer.side.tab('activity')`); await sleep(1500);
    const r = await js(`(()=>{const b=[...document.querySelectorAll('#sneeds [data-need]')];const sh=document.querySelector('.sh').getBoundingClientRect(),t=document.querySelector('#stabs').getBoundingClientRect();
      return {keys:b.map(x=>x.dataset.need),texts:b.map(x=>x.textContent.trim()),zero:b.filter(x=>x.classList.contains('zero')).map(x=>x.dataset.need),
        below:b.length?b[0].getBoundingClientRect().top>=t.bottom-1:false,inHead:b.every(x=>{const q=x.getBoundingClientRect();return q.bottom<=sh.bottom+1}),
        none:!!document.querySelector('#need-none:not([hidden])')&&getComputedStyle(document.querySelector('#need-none')).display!=='none'}})()`);
    assert.deepEqual(r.keys, ['need', 'run', 'done', 'hist'], 'the four icons in order: ' + JSON.stringify(r));
    assert.ok(r.below && r.inHead, 'they are the second row of the header, under the title: ' + JSON.stringify(r));
    assert.ok(!r.none, 'no "Nothing waits for you" line');
    if (r.texts[0] === '0') {
      assert.deepEqual(r.zero, ['need'], 'needs you 0 is grey');
      const before = await js(`document.getElementById('pane-activity').scrollTop`);
      await pressAt(`document.querySelector('#sneeds [data-need=need]')`, 'needs you 0');
      await sleep(400);
      assert.equal(await js(`document.getElementById('pane-activity').scrollTop`), before, '0 opens nothing');
    }
  }],
  ['ACTIVITY is closed by default (title + icons, the chat fills); an icon opens ONLY its group; the same icon closes it; dragging down shows all; back up closes', async () => {
    const vis = sel => `(()=>{const e=document.querySelector(${JSON.stringify(sel)});return !!e && e.getClientRects().length>0 && getComputedStyle(e).display!=='none'})()`;
    await js(`(()=>{const d=document.getElementById('hdiv');d.dispatchEvent(new MouseEvent('dblclick',{bubbles:true}))})()`); await sleep(500);
    assert.ok(await js(`document.getElementById('side').classList.contains('act-closed')`), 'closed by default');
    assert.ok(!(await js(vis('#pane-activity'))), 'no group rows while closed');
    assert.ok(await js(vis('#sneeds')), 'the row of icons stays');
    assert.equal(await js(`(document.getElementById('chtitle')||{}).textContent`), 'CHAT', 'the chat has its own title row');
    assert.ok(await js(`document.getElementById('chtitle').getBoundingClientRect().bottom<=document.getElementById('chat-provider').getBoundingClientRect().top+1`), 'CHAT above the Claude selector');
    await pressAt(`document.querySelector('#sneeds [data-need=run]')`, 'running'); await sleep(700);
    const one = await js(`({one:document.getElementById('side').classList.contains('act-one'),run:${vis('#ag-run')},done:${vis('#ag-done')},hist:${vis('#ag-hist')},need:${vis('#approvals')},open:document.getElementById('ag-run').open})`);
    assert.deepEqual(one, { one: true, run: true, done: false, hist: false, need: false, open: true }, 'only RUNNING shows, open: ' + JSON.stringify(one));
    await pressAt(`document.querySelector('#sneeds [data-need=run]')`, 'running again'); await sleep(500);
    assert.ok(await js(`document.getElementById('side').classList.contains('act-closed')`), 'the same icon closes it');
    const box = await js(`(()=>{const r=document.getElementById('hdiv').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()`);
    await page.drag ? page.drag(box[0], box[1], box[0], box[1] + 320) : js(`(()=>{const d=document.getElementById('hdiv'),r=d.getBoundingClientRect(),x=r.x+r.width/2;
      d.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,clientX:x,clientY:r.y+1,pointerId:1}));window.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:x,clientY:r.y+320,pointerId:1}));
      window.dispatchEvent(new PointerEvent('pointerup',{bubbles:true,clientX:x,clientY:r.y+320,pointerId:1}));})()`);
    await sleep(600);
    const all = await js(`({cls:document.getElementById('side').className,run:${vis('#ag-run')},done:${vis('#ag-done')},hist:${vis('#ag-hist')}})`);
    assert.ok(all.run && all.done && all.hist && !/act-closed|act-one/.test(all.cls), 'dragged down: every group: ' + JSON.stringify(all));
    await js(`(()=>{const d=document.getElementById('hdiv'),r=d.getBoundingClientRect(),x=r.x+r.width/2;
      d.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,clientX:x,clientY:r.y+1,pointerId:1}));window.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:x,clientY:0,pointerId:1}));
      window.dispatchEvent(new PointerEvent('pointerup',{bubbles:true,clientX:x,clientY:0,pointerId:1}));})()`);
    await sleep(600);
    assert.ok(await js(`document.getElementById('side').classList.contains('act-closed')`), 'dragged back up: closed again');
    // pulled all the way down: the chat folds to its header (CHAT and the Claude selector row) and an up arrow at its top right opens it again
    await js(`(()=>{const d=document.getElementById('hdiv'),r=d.getBoundingClientRect(),x=r.x+r.width/2,b=document.getElementById('side').getBoundingClientRect().bottom;
      d.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,clientX:x,clientY:r.y+1,pointerId:1}));window.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:x,clientY:r.y+60,pointerId:1}));
      window.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:x,clientY:b+50,pointerId:1}));window.dispatchEvent(new PointerEvent('pointerup',{bubbles:true,clientX:x,clientY:b+50,pointerId:1}));})()`);
    await sleep(600);
    const folded = await js(`(()=>{const ch=document.getElementById('chat').getBoundingClientRect(),t=document.getElementById('chtitle').getBoundingClientRect(),row=document.querySelector('#chat .chh').getBoundingClientRect(),
      o=document.getElementById('chopen'),or=o.getBoundingClientRect(),nw=document.getElementById('chnew').getBoundingClientRect();
      return {min:document.getElementById('side').classList.contains('chat-min'),h:Math.round(ch.height),head:Math.round(t.height+row.height),list:${vis('#chl')},form:${vis('#chf')},
        arrow:!o.hidden && or.width>0,above:or.bottom<=nw.top+2 && Math.abs((or.left+or.width/2)-(nw.left+nw.width/2))<24,groups:${vis('#ag-run')}}})()`);
    assert.ok(folded.min && !folded.list && !folded.form && Math.abs(folded.h - folded.head) <= 3, 'the chat is its header only: ' + JSON.stringify(folded));
    assert.ok(folded.arrow && folded.above, 'an up arrow at the top right, above the +: ' + JSON.stringify(folded));
    assert.ok(folded.groups, 'ACTIVITY has the panel');
    await pressAt(`document.getElementById('chopen')`, 'the up arrow'); await sleep(600);
    const back = await js(`({min:document.getElementById('side').classList.contains('chat-min'),closed:document.getElementById('side').classList.contains('act-closed'),list:${vis('#chl')}})`);
    assert.deepEqual(back, { min: false, closed: true, list: true }, 'the arrow opens the chat again (ACTIVITY back to its two rows)');
    const heads = await js(`(()=>{const sh=document.querySelector('.sh').getBoundingClientRect().height,t=document.getElementById('chtitle').getBoundingClientRect().height,row=document.querySelector('#chat .chh').getBoundingClientRect().height;return [Math.round(sh),Math.round(t+row)]})()`);
    assert.ok(Math.abs(heads[0] - heads[1]) <= 3, 'ACTIVITY header and CHAT header are the same height: ' + JSON.stringify(heads));
  }],
  ['Design: the groups are the board\'s sections (no Public kit, Fasteners or Wiring group); "fasteners" in Find lists the type first; no "No selection" dock, no Review view', async () => {
    await js(`BoardViewer.setWs('design')`); await sleep(1200);
    const g = await js(`[...document.querySelectorAll('#tl .tr')].filter(r=>r.querySelector('.tg,.grp')||/group/.test(r.className)).map(r=>r.textContent.trim().replace(/\\s+/g,' ')).slice(0,40)`);
    const tops = await js(`(()=>{const s=new Set();BoardViewer.parts.forEach(p=>{if(BoardViewer.has(p.id))s.add(BoardViewer.group(p.id))});return [...s]})()`);
    assert.ok(!tops.some(t => /^(Public kit|Fasteners|Wiring)$/.test(t)), 'no type or kit groups: ' + JSON.stringify(tops));
    const fg = await js(`(()=>{const f=BoardViewer.parts.filter(p=>/^(shcs|fhcs|bhcs|washer|nyloc|fnut|hnut|hbolt|tnut|pem)/.test(p.id));const by={};f.forEach(p=>{const k=BoardViewer.group(p.id);by[k]=(by[k]||0)+1});return by})()`);
    assert.ok(Object.keys(fg).length >= 4, 'the fasteners sit in several sections: ' + JSON.stringify(fg));
    assert.ok(!(await js(`(()=>{const e=document.getElementById('review-tools');return !!e && e.getClientRects().length>0})()`)), 'no Review view box');
    await js(`(()=>{const q=document.getElementById('q');q.focus();q.value='fasteners';q.dispatchEvent(new Event('input',{bubbles:true}))})()`); await sleep(900);
    const first = await js(`(document.querySelector('[role=listbox] [role=option][data-i="0"], #qres [role=option][data-i="0"]')||{}).textContent||''`);
    assert.match(first, /Type · Fasteners/, 'Find: the type comes first: ' + first);
    await js(`(()=>{const q=document.getElementById('q');q.value='';q.dispatchEvent(new Event('input',{bubbles:true}));q.blur()})()`); await sleep(500);
  }],
  ['right click on a component: the menu keeps its icons; the chat icon at its top right puts that exact component on the main chat as a chip', async () => {
    const row = await js(`(()=>{const r=[...document.querySelectorAll('#tl .tr')].find(r=>r.getClientRects().length && r.querySelector('.count')===null);const any=r||[...document.querySelectorAll('#tl .tr')].find(r=>r.getClientRects().length);
      if(!any)return null;any.scrollIntoView({block:'nearest'});const b=any.getBoundingClientRect();return {x:b.x+40,y:b.y+b.height/2}})()`);
    assert.ok(row, 'a row in the Browser');
    await js(`(()=>{const el=document.elementFromPoint(${row.x},${row.y}).closest('.tr');el.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:${row.x},clientY:${row.y},button:2}))})()`);
    await sleep(500);
    const m = await js(`(()=>{const menu=document.getElementById('component-menu')||document.querySelector('.component-pop:not([hidden])');if(!menu||menu.hidden)return null;
      const icons=[...menu.querySelectorAll('button[data-cmd]')].filter(b=>/^(fit|xray|transparent|isolate|hide)$/.test(b.dataset.cmd)).map(b=>{const s=b.querySelector('.mi-lead svg'),r=s&&s.getBoundingClientRect(),cs=s&&getComputedStyle(s);return [b.dataset.cmd,!!s&&r.width>=10&&cs.visibility==='visible'&&cs.display!=='none'&&parseFloat(cs.opacity)>0.3]});
      const chat=menu.querySelector('.menu-chat'),cr=chat&&chat.getBoundingClientRect(),mr=menu.getBoundingClientRect();
      return {icons,chat:!!chat,topRight:!!cr && cr.right>mr.right-40 && cr.top<mr.top+40,text:[...menu.querySelectorAll('.mi-name')].some(n=>/Chat about/.test(n.textContent)),sel:BoardViewer.selection()}})()`);
    assert.ok(m, 'the menu opens');
    assert.ok(m.icons.length >= 4 && m.icons.every(x => x[1]), 'each mode shows its icon (visible, not only present): ' + JSON.stringify(m.icons));
    assert.ok(m.chat && m.topRight && !m.text, 'the chat is an icon at the top right, not a line: ' + JSON.stringify({ chat: m.chat, topRight: m.topRight, text: m.text }));
    const at = await js(`(()=>{const r=document.querySelector('.menu-chat').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()`);
    await click(at[0], at[1]); await sleep(700);
    const chip = await js(`(()=>{const c=[...document.querySelectorAll('.tchip')].pop();return c?{text:c.textContent.trim(),tip:c.getAttribute('title')||''}:null})()`);
    assert.ok(chip, 'a chip on the message being written');
    assert.ok(m.sel.length >= 1 && m.sel.slice(0, 3).every(id => chip.tip.includes(id)) || m.sel.length > 4, 'the chip carries the exact ids of what was clicked: ' + JSON.stringify({ sel: m.sel.slice(0, 4), tip: chip.tip }));
  }],
  // (11 Dec, the Manufacturing check found it: 'Ask the chat' wrote into a chat folded to its header and nothing showed) every way into the chat unfolds it
  ['a chat folded to its header opens when something is put on it (the right-click chat icon), with the cursor in it', async () => {
    await js(`(()=>{const d=document.getElementById('hdiv'),r=d.getBoundingClientRect(),x=r.x+r.width/2,b=document.getElementById('side').getBoundingClientRect().bottom;
      d.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,clientX:x,clientY:r.y+1,pointerId:1}));window.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:x,clientY:r.y+60,pointerId:1}));
      window.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:x,clientY:b+50,pointerId:1}));window.dispatchEvent(new PointerEvent('pointerup',{bubbles:true,clientX:x,clientY:b+50,pointerId:1}));})()`);
    await sleep(600);
    assert.ok(await js(`document.getElementById('side').classList.contains('chat-min')`), 'the chat folded to its header first');
    const row = await js(`(()=>{const r=[...document.querySelectorAll('#tl .tr')].find(r=>r.getClientRects().length);if(!r)return null;r.scrollIntoView({block:'nearest'});const b=r.getBoundingClientRect();return {x:b.x+40,y:b.y+b.height/2}})()`);
    assert.ok(row, 'a row in the Browser');
    await js(`(()=>{const el=document.elementFromPoint(${row.x},${row.y}).closest('.tr');el.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:${row.x},clientY:${row.y},button:2}))})()`);
    await sleep(500);
    const at = await js(`(()=>{const c=document.querySelector('.menu-chat');if(!c)return null;const r=c.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()`);
    assert.ok(at, 'the menu\'s chat icon'); await click(at[0], at[1]);
    const state = `({min:document.getElementById('side').classList.contains('chat-min'),focus:(document.activeElement||{}).id,list:document.getElementById('chl').getClientRects().length>0})`;
    for (let i = 0; i < 25; i++) { const o = await js(state); if (!o.min && o.focus === 'cht' && o.list) break; await sleep(200); }
    const o = await js(state);
    assert.ok(!o.min && o.focus === 'cht' && o.list, 'the chat unfolded, its messages showing, the cursor in it: ' + JSON.stringify(o));
  }],
  ['the Inspector is one quiet title line by default (no "No selection"); typing "washer" finds washers, not the Fasteners type; the toolbar draws the same icons as the menu', async () => {
    await js(`BoardViewer.setWs('design')`); await sleep(600);
    const d = await js(`(()=>{const p=document.getElementById('panel');return {folded:p.classList.contains('folded'),title:document.getElementById('pt').textContent.trim(),h:Math.round(p.getBoundingClientRect().height)}})()`);
    assert.ok(d.folded && d.title !== 'No selection' && d.h <= 48, 'folded to its title line: ' + JSON.stringify(d));
    await js(`(()=>{const q=document.getElementById('q');q.focus();q.value='washer';q.dispatchEvent(new Event('input',{bubbles:true}))})()`); await sleep(900);
    const first = await js(`(document.querySelector('#qres [role=option][data-i="0"]')||{}).textContent||''`);
    assert.ok(first && !/Type ·/.test(first), '"washer" lists washers first: ' + first);
    await js(`(()=>{const q=document.getElementById('q');q.value='';q.dispatchEvent(new Event('input',{bubbles:true}));q.blur()})()`); await sleep(300);
    // (15 Dec) the shared icons are the kit's (ui-kit.js): each button's svg names its icon and holds the kit's drawing of it
    const icons = await js(`[...document.querySelectorAll('button[title="X-ray"] svg,button[title="Transparent"] svg')].map(s=>s.innerHTML&&s.innerHTML===(()=>{const k=document.createElementNS('http://www.w3.org/2000/svg','svg');k.innerHTML=UIKit.inner(s.dataset.icon);return k.innerHTML})()?s.dataset.icon:'?')`);
    assert.ok(icons.includes('xray') && icons.includes('transparent'), 'the toolbar uses the shared icons: ' + JSON.stringify(icons));
  }],
  ['the chat: the owner\'s messages lean right on a light panel, the agent\'s lean left with a thin rule', async () => {
    await js(`BoardViewer.side.open(true,true)`); await sleep(800);
    const m = await js(`(()=>{const me=document.querySelector('.cm2.me'),co=document.querySelector('.cm2.co');if(!me||!co)return null;const a=getComputedStyle(me),b=getComputedStyle(co);
      return {meLeft:parseFloat(a.marginLeft),meBg:a.backgroundColor,coRight:parseFloat(b.marginRight),coRule:parseFloat(b.borderLeftWidth)}})()`);
    if (m) assert.ok(m.meLeft > 10 && !/rgba\(0, 0, 0, 0\)|transparent/.test(m.meBg) && m.coRight > 10 && m.coRule >= 2, 'two sides: ' + JSON.stringify(m));
  }],
  ['the folded strip: the Activity icons on top, the chat icon at its bottom with the number of new replies; it opens the chat', async () => {
    if (!(await js(`document.getElementById('side').classList.contains('folded')`))) { const f = await page.box('#sfold'); await click(f.x, f.y); await sleep(600); }
    const s = await js(`(()=>{const sd=document.getElementById('side').getBoundingClientRect(),c=document.getElementById('schat').getBoundingClientRect();return {inStrip:c.left>=sd.left-1&&c.right<=sd.right+1,nearBottom:sd.bottom-c.bottom<40,w:c.width}})()`);
    assert.ok(s.inStrip && s.nearBottom && s.w > 10, 'the chat icon sits at the strip\'s bottom: ' + JSON.stringify(s));
    await js(`(()=>{const d=document.createElement('div');d.className='cm2 co probe';document.getElementById('chl').append(d)})()`); await sleep(300);
    assert.equal(await js(`document.querySelector('#schat b').textContent`), '1', 'a reply that came while folded is counted');
    const b = await page.box('#schat'); await click(b.x, b.y);
    const state = `({folded:document.getElementById('side').classList.contains('folded'),focus:(document.activeElement||{}).id,n:document.querySelector('#schat b').textContent})`;
    for (let i = 0; i < 25; i++) { const o = await js(state); if (!o.folded && o.focus === 'cht' && o.n === '') break; await sleep(200); }          // (11 Dec: waits for it, up to 5 s, instead of a fixed 0.7 s)
    const o = await js(state);
    assert.ok(!o.folded && o.focus === 'cht' && o.n === '', 'it opens the chat with the cursor in it, the count clears: ' + JSON.stringify(o));
    await js(`document.querySelectorAll('#chl .probe').forEach(e=>e.remove())`);
  }],
  ['the resolved records open over the page, through a real link (nothing hidden)', async () => {
    await js(`BoardViewer.setWs('manufacturing')`); await toBom(); await until(`!!document.querySelector('#bom-status > summary') && /Status · [0-9]/.test(document.querySelector('#bom-status > summary').textContent) && !document.getElementById('bom-status').hidden`, 'the Status line', 60000);
    if (!(await js(`document.getElementById('bom-status').open`))) await pressAt(`document.querySelector('#bom-status > summary')`, 'the Status line');
    await until(`!!document.querySelector('.bom-review-line a') && document.querySelector('.bom-review-line a').getClientRects().length>0`, 'the BOM shows its records line');
    await sleep(2000);          // (the BOM settles: its places and issues load once)
    const href = await js(`(document.querySelector('.bom-review-line a')||{}).href||''`);
    assert.match(href, /\/bom\?/, 'the records keep their real address: ' + href);
    const before = await js(`location.href`);
    await pressAt(`document.querySelector('.bom-review-line a')`, 'Resolved records');
    await until(`!!document.querySelector('dialog.srcview[open] iframe')`, 'the records open in a viewer over the page', 15000);
    assert.equal(await js(`location.href`), before, 'still on the page');
    // (13 Dec: one kit choice, on the Design page; a duplicate elsewhere only adds complexity) the records are of the kit chosen on the Design
    // page and have no kit choice of their own
    assert.equal(new URL(href).searchParams.get('kit'), await js(`BoardViewer.viewpoint().kit`), 'the records of the Design page\'s kit');
    await until(`(()=>{const d=document.querySelector('dialog.srcview[open] iframe')?.contentDocument;return !!d && /Needs attention/.test(d.body?.textContent||'');})()`, 'the records drawn', 30000);
    assert.ok(await js(`(()=>{const d=document.querySelector('dialog.srcview[open] iframe').contentDocument;
      return ![...d.querySelectorAll('label span')].some(s=>s.textContent.trim()==='Kit') && ![...d.querySelectorAll('select option')].some(o=>o.value==='public');})()`), 'no kit choice in the records');
  }],
  // (11 Dec, found by the full run) on a project page a long chat squeezed the panel's header: its row of icons sat under the CHAT title
  ['a project page with a long chat: the panel header keeps its two rows; the icons never sit under the CHAT title', async () => {
    await page.goto(base + '/p/' + FIXTURES.tray + '/'); await until(`!!window.BoardViewer && BoardViewer.ready && BoardViewer.parts && BoardViewer.parts.length`, 'the tray loads');
    await until(`document.querySelectorAll('#chl .cm2').length>3`, 'its chat', 30000); await sleep(800);
    const m = await js(`(()=>{const R=s=>document.querySelector(s).getBoundingClientRect();const sh=R('#side > .sh'),ic=R('#sneeds'),ct=R('#chtitle');
      return {closed:document.getElementById('side').classList.contains('act-closed'),header:Math.round(sh.bottom),icons:[Math.round(ic.top),Math.round(ic.bottom)],chat:Math.round(ct.top)}})()`);
    assert.ok(m.closed && m.icons[1] <= m.header + 0.5 && m.chat >= m.header - 0.5, 'the icons inside the header, the CHAT title under it: ' + JSON.stringify(m));
  }],
  // (11 Dec) the tablet: the same closed ACTIVITY under the 3D; folded, one row along the bottom; MECHANISMS covered the workspace select and the triad
  ['the tablet (820 px): ACTIVITY closed under the 3D; folded it is one row along the bottom; MECHANISMS above the workspace select; the triad uncovered', async () => {
    await page.goto(base + '/p/' + FIXTURES.kart + '/'); await until(`!!window.BoardViewer && BoardViewer.ready && BoardViewer.parts && BoardViewer.parts.length`, 'the kart loads');
    await page.send('Emulation.setDeviceMetricsOverride', { width: 820, height: 800, deviceScaleFactor: 1, mobile: false }); await sleep(1500);
    try {
      const B = `(s=>{const e=typeof s==='string'?document.querySelector(s):s;if(!e)return null;const r=e.getBoundingClientRect();return r.width?{l:r.left,t:r.top,r:r.right,b:r.bottom}:null})`;
      const o = await js(`(()=>{const B=${B},t=B('#triad'),e=document.elementFromPoint((t.l+t.r)/2,(t.t+t.b)/2);
        return {cls:document.getElementById('side').className,pane:document.getElementById('pane-activity').getClientRects().length,sel:B('#as-mobile'),kin:B('#kin'),hit:e===BoardViewer.canvas}})()`);
      assert.ok(/act-closed/.test(o.cls) && !o.pane, 'ACTIVITY closed: ' + JSON.stringify(o));
      assert.ok(o.hit, 'the triad is not covered: ' + JSON.stringify(o));
      assert.ok(o.kin && o.sel && o.kin.b <= o.sel.t - 4, 'MECHANISMS above the select: ' + JSON.stringify(o));
      const f = await page.box('#sfold'); await click(f.x, f.y); await sleep(800);
      const s = await js(`(()=>{const B=${B},st=B('#side'),items=[B('#schat'),B('#sfold')].concat([...document.querySelectorAll('#sneeds button')].map(B));
        const inside=items.every(i=>i&&i.t>=st.t-1&&i.b<=st.b+1&&i.r<=st.r+1),overlap=items.some((a,i)=>items.some((b,j)=>j>i&&a&&b&&a.l<b.r-1&&b.l<a.r-1&&a.t<b.b-1&&b.t<a.b-1));
        return {folded:document.getElementById('side').classList.contains('folded'),inside,overlap,n:items.length,strip:st}})()`);
      assert.ok(s.folded && s.inside && !s.overlap && s.n >= 6, 'one row inside the strip, nothing overlapping: ' + JSON.stringify(s));
      const f2 = await page.box('#sfold'); await click(f2.x, f2.y); await sleep(600);
      assert.ok(!(await js(`document.getElementById('side').classList.contains('folded')`)), 'the chevron opens it again');
    } finally { await page.send('Emulation.setDeviceMetricsOverride', { width: page.width, height: page.height, deviceScaleFactor: 1, mobile: false }); }
  }],
]);
await page.close?.();
process.exit(failed ? 1 : 0);
