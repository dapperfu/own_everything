// UX pass B, lane 'layout' (the review of 10 Dec): the header's title and brief, the brief pop-up that replaced the brief page, ONE timeline that
// replaced the CAD history page, the same fold chevron in every left panel, Manufacturing in X-ray with the made parts lit, the catalog shops and the
// delivery destination in the BOM. Real pointer input (CDP mouse events at the element boxes); every test also asserts zero page exceptions.
//   node v10/study/check_ux_layout.mjs <scratch-dashboard-url> [project-id: the tray fixture]
// Fixtures (ui_serve.sh's copy of the data): the tray (a picture in its brief, ~20 revisions, every part 3D printed, so laser, bending and CNC have no
// part), the camera mount (bought and made parts, a picture, a measurement that needs the owner, an agent's point loads) and the board. The check WRITES
// to the scratch copy (a new project with a video brief, an upload, restores, a size edit, a face load, the destination): run it against a scratch
// dashboard, never :8765.
// Round 2 (the independent verifier's findings): a brief spoken into a video is a brief; the title shows whole from 1024 down to 700 px; the visited
// revision's who, what and when read in full (a phone, the keyboard); the board keeps its CAD history (an older revision: Restore, Open in 3D, its
// features and sheet with the assembly steps); every load anchor reads; the catalog shops' notes open without a hover; the BOM links the review records.
import assert from 'node:assert/strict';
import { mkdtemp, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { FIXTURES, SHIFT, args, installReader, launch, readPixels, rgbDistance, runTests, sleep } from './ux_cdp.mjs';

const { base, board } = args('check_ux_layout.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const TRAY = process.argv[3] || FIXTURES.tray, CAM = FIXTURES.camera, KART = FIXTURES.kart;          // (args() defaults to the kart; this check needs the tray)
const SPOKEN = process.env.UX_SPOKEN || 'a6fc24ad3c10a5ff78c0';          // (a project whose brief is a recorded video and a chat message, no typed description)
const page = await launch();
const { js, click, key } = page;
const url = id => base + '/p/' + id + '/';
const plain = 'document.readyState==="complete"';
const W = ms => sleep(ms);
async function press(selector, what = selector) {                     // a real click at the element's centre (scrolled into view first)
  await js(`document.querySelector(${JSON.stringify(selector)})?.scrollIntoView({block:'nearest',inline:'nearest'})`);
  const b = await page.box(selector); assert.ok(b, what + ': on screen');
  await click(b.x, b.y);
}
async function pressText(selector, text) {                             // a real click on the element of `selector` whose text starts with `text`
  const at = await js(`(()=>{const e=[...document.querySelectorAll(${JSON.stringify(selector)})].find(e=>e.textContent.trim().startsWith(${JSON.stringify(text)}));
    if(!e)return null;e.scrollIntoView({block:'nearest',inline:'nearest'});const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, '"' + text + '" in ' + selector); await click(at[0], at[1]);
}
async function closeSheetIfOpen() {                                     // (13 Dec) a Manufacturing method's printers' or suppliers' pop-up, closed by Esc
  if (await js(`!!document.querySelector('dialog[open] .mfg-sheet')`)) { await key('Escape'); await page.until(`!document.querySelector('dialog[open] .mfg-sheet')`, 'the method\'s pop-up closed', 8000); }
}
async function newer(id, than, what, ms = 120000) {                    // the project's head moves past `than` (a save made a new revision)
  for (let t = 0; t < ms; t += 500) { if (await head(id) > than) return; await sleep(500); }
  throw Error('Timed out: ' + what);
}
const fetchJSON = p => js(`fetch(${JSON.stringify(p)},{cache:'no-store'}).then(r=>r.json())`);
const status = p => js(`fetch(${JSON.stringify(p)},{redirect:'manual'}).then(r=>({status:r.status,type:r.type}))`);
const head = (id) => fetchJSON('/p/' + id + '/history/latest').then(r => r.revision);
async function at(id) {                                               // the project's page, loaded once (a test run alone loads it itself)
  if (await js(`location.pathname`).catch(() => '') !== '/p/' + id + '/' || !(await js('!!window.BoardViewer?.ready').catch(() => false))) await page.goto(url(id));
}
const dialogOpen = () => js(`!!document.getElementById('project-brief-drawer')?.open`);
async function openBrief() { await press('#brief-open', 'the brief line'); await page.until(`document.getElementById('project-brief-drawer')?.open && document.querySelector('.bp-body .bp-media')`, 'the brief pop-up with its pictures', 20000); }
async function closeBrief() { await key('Escape'); await page.until(`!document.getElementById('project-brief-drawer')?.open`, 'the pop-up closed', 5000); }
const track = k => press(`.tl-tracks [data-track=${k}]`, 'the ' + k + ' track');
// (11 Dec) the timeline is closed when a page opens and its button opens it; auto: the URL itself opens it (a feature or a revision in it)
async function railOn(auto = false) {
  const open = `document.querySelector('#feature-dock:not([hidden]) .tl-tracks')`;
  if (!auto) {
    await page.until(`!!window.BoardViewer?.ready && (!!${open} || (b=>!!b && !b.hidden && b.getBoundingClientRect().width>0)(document.getElementById('feature-launch')))`, 'the timeline button', 30000);
    if (!(await js(`!!${open}`))) await press('#feature-launch', 'the timeline button');
  }
  await page.until(open, 'the timeline', 30000);
}
// a part's own surface point on the canvas, in view and not covered: [x, y] in canvas pixels
const anchorOf = id => js(`(()=>{const a=BoardViewer.anchor(${JSON.stringify(id)}),q=a&&BoardViewer.toScreen(a),c=BoardViewer.canvas;if(!q||q[0]<2||q[1]<2||q[0]>c.clientWidth-2||q[1]>c.clientHeight-2)return null;return [Math.round(q[0]),Math.round(q[1])];})()`);
async function pixel(q) { const r = await readPixels(page, { x: q[0], y: q[1], w: 1, h: 1 }); return r.at(r.x0, r.y0); }
const desk = () => page.send('Emulation.setDeviceMetricsOverride', { width: page.width, height: page.height, deviceScaleFactor: 1, mobile: false }).then(() => W(700));
// a new project as the Projects page makes it, and a video added to its brief as the pop-up or a phone adds it (a tiny MP4 header is enough)
const newProject = name => js(`(async()=>{const t=(await (await fetch('/projects')).text()).match(/name="project-token" content="([^"]+)"/)[1];
  const r=await fetch('/projects',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':t},body:JSON.stringify({name:${JSON.stringify(name)},provider:'claude'})});
  const d=await r.json();if(!r.ok)throw Error(d.error);return d.id;})()`);
const uploadVideo = (id, name) => js(`(async()=>{const t=(await (await fetch('/p/${id}/brief/record')).json()).token;
  const head=[0,0,0,28,102,116,121,112,105,115,111,109,0,0,2,0,105,115,111,109,105,115,111,50,109,112,52,49],bytes=new Uint8Array(head.length+64);bytes.set(head);
  const r=await fetch('/p/${id}/upload?name='+encodeURIComponent(${JSON.stringify(name)}),{method:'POST',headers:{'X-Project-Token':t},body:bytes});if(r.status!==201)throw Error('upload '+r.status);return (await r.json()).id;})()`);
// the timeline's visited line: its parts, and whether any of them is cut or leaves the timeline
const railLine = () => js(`(()=>{const l=document.querySelector('.tl-label'),m=l.querySelector('.tl-meta'),w=l.querySelector('.tl-what'),r=e=>e.getBoundingClientRect(),d=r(document.getElementById('feature-dock')),lr=r(l);
  return {meta:m?.textContent||'',what:w?.textContent||'',plain:l.textContent,peek:l.classList.contains('tl-peek'),metaCut:!m||m.scrollWidth>m.clientWidth+1,whatCut:!w||w.scrollWidth>w.clientWidth+1||w.scrollHeight>w.clientHeight+1,
    inside:lr.width>0&&lr.top>=d.top-1&&lr.bottom<=d.bottom+1&&lr.left>=d.left-1&&lr.right<=d.right+1};})()`);

const tests = [
  // ---- L1: the header ----
  ['L1 the header: the project title in the middle, the brief\'s one line beside it, no arrow and no link to a brief page', async () => {
    await page.goto(url(TRAY));
    const d = await fetchJSON('/p/' + TRAY + '/detail'), note = d.entries.filter(e => e.kind === 'note').at(-1);
    const h = await js(`(()=>{const h=document.querySelector('header h1'),r=h.getBoundingClientRect(),c=document.getElementById('ptitle').getBoundingClientRect(),b=document.getElementById('brief-open');
      return {text:h.textContent,links:h.querySelectorAll('a').length,arrow:/▾/.test(document.querySelector('header').textContent),mid:(c.left+c.right)/2,w:innerWidth,
        line:document.getElementById('brief-line').textContent,shown:!b.hidden&&b.getBoundingClientRect().width>0,briefLinks:[...document.querySelectorAll('a[href]')].filter(a=>/\\/brief(\\b|$)/.test(new URL(a.href).pathname)).length};})()`);
    assert.equal(h.text, d.name, 'the title is the project name');
    assert.equal(h.links, 0, 'the title links nowhere'); assert.equal(h.arrow, false, 'no ▾ arrow');
    assert.ok(Math.abs(h.mid - h.w / 2) < 40, 'the title block is centred: ' + h.mid + ' of ' + h.w);
    assert.ok(h.shown && note.content.startsWith(h.line.replace(/…$/, '')), 'the brief line is the first sentence of the description: ' + h.line);
    assert.equal(h.briefLinks, 0, 'no link to a /brief page anywhere');
  }],
  ['L1 a click on the brief line opens the brief as a pop-up on this page; Esc closes it and the focus comes back', async () => {
    await at(TRAY);
    const before = await js('location.pathname');
    await openBrief();
    assert.equal(await js('location.pathname'), before, 'no navigation');
    assert.equal(await js(`document.getElementById('project-brief-drawer').matches(':modal')`), true, 'a modal dialog');
    await closeBrief();
    assert.equal(await js('document.activeElement?.id'), 'brief-open', 'the focus is back on the brief line');
  }],
  ['L1 a brief spoken into a video is a brief: the header shows it (never "Add the brief"), the pop-up shows it with Add note (never the empty form)', async () => {
    await at(TRAY);          // (the requests below go from a dashboard page)
    const id = await newProject('Layout check · video brief ' + Date.now());
    await uploadVideo(id, 'spoken-brief.mp4');
    await page.goto(url(id), plain + ` && document.getElementById('brief-line')?.dataset.ready`);
    const h = await js(`({line:document.getElementById('brief-line').textContent,empty:document.getElementById('brief-open').classList.contains('empty')})`);
    assert.equal(h.empty, false, 'not the empty, dashed style: ' + JSON.stringify(h));
    assert.notEqual(h.line, 'Add the brief'); assert.match(h.line, /1 video/, 'the line says what the brief is');
    await press('#brief-open', 'the brief line');
    await page.until(`document.getElementById('project-brief-drawer')?.open && document.querySelector('.bp-body .bp-desc')`, 'the pop-up', 20000);
    const s = await js(`({heading:document.querySelector('.bp-desc h3').textContent,form:!!document.querySelector('.bp-desc .bp-note'),add:!!document.querySelector('.bp-desc .bp-addnote:not([hidden])'),
      says:document.querySelector('.bp-desc').textContent,tiles:document.querySelectorAll('.bp-media .bp-tile:not(.bp-drop) video').length})`);
    assert.equal(s.heading, 'Description', 'not "What are you building?"'); assert.equal(s.form, false, 'no empty description form');
    assert.ok(s.add, 'Add note'); assert.equal(s.tiles, 1, 'the video'); assert.match(s.says, /the brief is in the video/i);
    await closeBrief();
    // a recorded brief with the owner's message in the chat and the AI working brief (no typed description): the line is the owner's first message
    const rec = await js(`fetch('/p/${SPOKEN}/brief/record').then(r=>r.ok?r.json():null)`);
    if (!rec || !rec.sources?.length) { console.log('  (no spoken-brief fixture ' + SPOKEN + ' in this data)'); return; }
    const d = await fetchJSON('/p/' + SPOKEN + '/detail'), said = rec.sources.find(s => s.kind === 'prompt' && s.text.trim());
    assert.ok(!d.entries.some(e => e.kind === 'note') && said, 'the fixture: no typed description, a message');
    await page.goto(url(SPOKEN), plain + ` && document.getElementById('brief-line')?.dataset.ready`);
    const line = await js(`document.getElementById('brief-line').textContent`);
    assert.ok(line.length > 10 && said.text.startsWith(line.replace(/…$/, '')), 'the first message\'s first sentence: ' + line);
    await openBrief();
    assert.ok((await js(`document.querySelector('.bp-desc .bp-text').textContent`)).startsWith(said.text.slice(0, 40)), 'the pop-up shows the owner\'s words');
    await closeBrief();
  }],
  ['L1 from 1024 down to 700 px the project title shows whole: the brief line beside it gives way first, down to its icon', async () => {
    try {
      for (const id of [KART, TRAY]) {
        await page.goto(url(id));
        for (const w of [1024, 900, 760, 700]) {
          await page.send('Emulation.setDeviceMetricsOverride', { width: w, height: 800, deviceScaleFactor: 1, mobile: false }); await W(500);
          const m = await js(`(()=>{const h=document.querySelector('header h1'),b=document.getElementById('brief-open');return {title:h.textContent,cut:h.scrollWidth>h.clientWidth+1,brief:Math.round(b.getBoundingClientRect().width),page:document.documentElement.scrollWidth};})()`);
          assert.equal(m.cut, false, m.title + ' at ' + w + ' px: the whole title (' + JSON.stringify(m) + ')');
          assert.ok(m.brief >= 34, 'the brief stays on screen at ' + w + ' px'); assert.ok(m.page <= w, 'no sideways scroll at ' + w + ' px');
        }
      }
    } finally { await desk(); }
  }],
  // ---- L2: the pop-up holds the brief page's content ----
  ['L2 the pop-up: description, pictures and videos, the working brief and its versions, every input, opened large', async () => {
    await at(TRAY);
    await openBrief();
    const rec = await fetchJSON('/p/' + TRAY + '/brief/record'), d = await fetchJSON('/p/' + TRAY + '/detail');
    const media = d.entries.filter(e => e.kind === 'media').length;
    const s = await js(`(()=>{const b=document.querySelector('.bp-body');return {desc:!!b.querySelector('.bp-desc .bp-text'),tiles:b.querySelectorAll('.bp-media .bp-tile:not(.bp-drop)').length,
      req:b.querySelectorAll('.bp-req .bp-list li').length,versions:document.querySelectorAll('.bp-version option').length,tabs:[...document.querySelectorAll('.bp-tabs [role=tab]:not([hidden])')].map(t=>t.textContent)};})()`);
    assert.ok(s.desc, 'the description'); assert.equal(s.tiles, media, 'every picture and video as a tile');
    assert.equal(s.req, rec.requirements.requirements.length + rec.requirements.open.length, 'the working brief\'s requirements and questions');
    assert.equal(s.versions, rec.versions.length, 'the brief\'s versions');
    await pressText('.bp-tabs [role=tab]', 'Inputs');
    assert.equal(await js(`document.querySelectorAll('.bp-inputs section').length`), rec.sources.length, 'every original input');
    await pressText('.bp-tabs [role=tab]', 'Brief');
    await press('.bp-media .bp-tile:not(.bp-drop)', 'the first picture');
    await page.until(`!document.querySelector('.bp-viewer').hidden && document.querySelector('.bp-stage img,.bp-stage video')`, 'the picture opened large', 8000);
    await key('Escape');
    assert.equal(await js(`document.querySelector('.bp-viewer').hidden`), true, 'Esc closes the picture');
    assert.equal(await dialogOpen(), true, 'and keeps the brief open');
    await closeBrief();
  }],
  ['L2 a picture and a video added from this computer upload into the brief and show at once', async () => {
    const dir = await mkdtemp(join(tmpdir(), 'ux-layout-'));
    const png = join(dir, 'layout-check.png'), mp4 = join(dir, 'layout-check.mp4');
    await writeFile(png, Buffer.from('89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d4944415478da63f8cfc0f01f0005000201a0e6e4a20000000049454e44ae426082', 'hex'));
    await writeFile(mp4, Buffer.concat([Buffer.from('0000001c6674797069736f6d0000020069736f6d69736f326d703431', 'hex'), Buffer.alloc(64)]));
    await at(TRAY);
    const before = (await fetchJSON('/p/' + TRAY + '/detail')).entries.filter(e => e.kind === 'media').length;
    await openBrief();
    const { result } = await page.send('Runtime.evaluate', { expression: `document.querySelector('.bp-media input[type=file]')` });
    await page.send('DOM.setFileInputFiles', { files: [png, mp4], objectId: result.objectId });
    await page.until(`document.querySelectorAll('.bp-media .bp-tile:not(.bp-drop)').length===${before + 2}`, 'two new tiles', 30000);
    const after = (await fetchJSON('/p/' + TRAY + '/detail')).entries.filter(e => e.kind === 'media');
    assert.equal(after.length, before + 2, 'saved in the project');
    assert.ok(await js(`!!document.querySelector('.bp-media .bp-tile video') && !!document.querySelector('.bp-media .bp-play')`), 'the video shows as a video tile');
    await closeBrief();
  }],
  ['L2 measurements: the one that needs the owner is in the pop-up, with its form', async () => {
    await page.goto(url(CAM));
    await openBrief();
    const q = (await fetchJSON('/p/' + CAM + '/detail')).questions, pending = q.filter(x => x.value === null);
    assert.ok(pending.length, 'the fixture has a measurement to give');
    assert.ok(await js(`!!document.querySelector('.bp-needs')`), 'the brief says a measurement needs the owner');
    await press('.bp-needs', 'the needs-you line');
    await page.until(`document.querySelector('#brief-tab-measurements[aria-selected=true]') && document.querySelectorAll('.bp-pending .question').length===${pending.length}`, 'the measurement forms', 8000);
    await closeBrief();
  }],
  ['L2 the phone: the pop-up\'s Phone button gives the pairing code (or the reason it cannot), on this page', async () => {
    await at(CAM);
    await openBrief();
    await pressText('.bp-media .bp-sh button', 'Phone');
    await page.until(`document.querySelector('.bp-phone') && (document.querySelector('.bp-qr svg rect') || /Wi-Fi|phone|QR/i.test(document.querySelector('.bp-phone').textContent))`, 'the phone panel', 15000);
    const t = await js(`document.querySelector('.bp-phone').innerText`);
    console.log('  phone panel: ' + t.replace(/\s+/g, ' ').slice(0, 120));
    await closeBrief();
  }],
  ['L2 a phone at 390 px: the pop-up fills the screen, no sideways scroll, three tiles a row, its tabs reachable', async () => {
    await at(CAM);
    await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true }); await W(900);
    try {
      const hb = await js(`(()=>{const r=document.getElementById('brief-open').getBoundingClientRect(),t=document.querySelector('header h1').getBoundingClientRect();return {w:r.width,h:r.height,title:t.width,scroll:document.documentElement.scrollWidth}})()`);
      assert.ok(hb.w >= 40 && hb.h >= 40, 'the brief icon is a 40 px target: ' + JSON.stringify(hb));
      assert.ok(hb.title >= 120, 'the title keeps the room: ' + hb.title);
      await openBrief();
      const r = await js(`(()=>{const d=document.getElementById('project-brief-drawer').getBoundingClientRect(),b=document.querySelector('.bp-body');
        return {w:d.width,h:d.height,x:d.left,sw:b.scrollWidth,cw:b.clientWidth,page:document.documentElement.scrollWidth,cols:getComputedStyle(document.querySelector('.bp-grid')).gridTemplateColumns.split(' ').length,
          close:document.querySelector('.bp-close').getBoundingClientRect().width};})()`);
      assert.ok(r.w >= 389 && r.h >= 800 && r.x <= 0.5, 'full screen: ' + JSON.stringify(r));
      assert.ok(r.sw <= r.cw + 1 && r.page <= 391, 'no sideways scroll: ' + JSON.stringify(r));
      assert.equal(r.cols, 3, 'three tiles a row'); assert.ok(r.close >= 40, 'a 40 px close');
      await pressText('.bp-tabs [role=tab]', 'Measurements');
      await page.until(`document.querySelector('#brief-tab-measurements[aria-selected=true]')`, 'the measurements tab', 4000);
      await closeBrief();
    } finally { await page.send('Emulation.setDeviceMetricsOverride', { width: page.width, height: page.height, deviceScaleFactor: 1, mobile: false }); await W(600); }
  }],
  ['L2 old links: /brief opens the project page with the pop-up open; #measurements opens that tab; the board\'s too', async () => {
    const r = await status('/p/' + TRAY + '/brief');
    assert.equal(r.type, 'opaqueredirect', 'the brief page redirects');
    await page.goto(url(TRAY) + 'brief');
    assert.equal(await js('location.pathname+location.search'), '/p/' + TRAY + '/?brief=open');
    await page.until(`document.getElementById('project-brief-drawer')?.open`, 'the pop-up open', 15000);
    await closeBrief();
    await page.goto(url(CAM) + 'brief#measurements');
    await page.until(`document.querySelector('#brief-tab-measurements[aria-selected=true]')`, 'the measurements tab', 15000);
    await closeBrief();
    assert.equal((await status('/p/folding-board/brief')).type, 'opaqueredirect', 'the board\'s brief page redirects too');
  }],
  // (14 Dec: a Drawings tab in some projects only was not coherent) a project page has no Drawings workspace, as
  // the board: an old link (#ws=drafter), a hash change to it and BoardViewer.setWs('drafter') all land on Design (until 14 Dec the last two opened the
  // removed Drawings table)
  ['L2 old links: #ws=drafter (the Drawings tab, gone), a hash change to it and setWs(\'drafter\') open Design on a project page', async () => {
    const onDesign = async what => assert.deepEqual(await js(`({ws:BoardViewer.ws(),title:document.getElementById('wst').textContent,
      rail:[...document.querySelectorAll('#rail [aria-pressed=true]')].map(b=>b.dataset.ws),pane:!document.getElementById('ws-design').hidden,
      phone:document.getElementById('as-mobile').value,drawings:document.querySelectorAll('#ws-drafter,.draft-drawings').length})`),
    { ws: 'design', title: 'Design', rail: ['design'], pane: true, phone: 'design', drawings: 0 }, what);
    await page.goto('about:blank', 'true'); await page.goto(url(TRAY) + '#ws=drafter');
    await onDesign('the old link opens Design');
    await js(`BoardViewer.setWs('analysis')`); await W(800);
    assert.equal(await js('BoardViewer.ws()'), 'analysis');
    await js(`location.hash='ws=drafter'`);
    await page.until(`BoardViewer.ws()!=='analysis'`, 'the hash change handled', 10000); await W(300);
    await onDesign('a hash change to #ws=drafter opens Design');
    await js(`BoardViewer.setWs('analysis')`); await W(800);
    await js(`BoardViewer.setWs('drafter')`); await W(500);
    await onDesign('setWs(\'drafter\') opens Design');
  }],
  // ---- L3: one timeline instead of the CAD history page ----
  ['L3 the old CAD history URL opens the project page at the timeline, on that component and feature', async () => {
    await at(TRAY);
    const rev = await head(TRAY);
    await page.goto(url(TRAY) + 'history?rev=' + rev + '&part=slim-fc&feature=guide-bore');
    assert.equal(await js('location.pathname'), '/p/' + TRAY + '/', 'the project page');
    await railOn(true);
    await page.until(`document.querySelector('.tl-tracks [data-track=features][aria-pressed=true]') && document.querySelector('.tl-marks [aria-current=true]')`, 'the Features track', 20000);
    const t = await js(`({sel:BoardViewer.selected(),label:document.querySelector('.tl-label').textContent,at:[...document.querySelectorAll('.tl-marks button')].findIndex(b=>b.getAttribute('aria-current')==='true')})`);
    assert.equal(t.sel, 'slim-fc', 'that component'); assert.equal(t.at, 3, 'its third feature (guide-bore): ' + t.label);
    assert.equal((await status('/project-assets/cad-history.js')).status, 404, 'the old page\'s code is gone');
    assert.equal((await status('/p/' + TRAY + '/history')).type, 'opaqueredirect', 'the bare URL redirects too');
  }],
  ['L3 Project track: every revision with who, what and when; an older one shows in 3D with Restore, which makes it current as a new revision', async () => {
    await at(TRAY); await railOn();
    await track('revisions');
    await page.until(`document.querySelectorAll('.tl-marks button').length>3`, 'the revisions', 15000);
    const state = await fetchJSON('/p/' + TRAY + '/history/state');
    const marks = await js(`[...document.querySelectorAll('.tl-marks button')].map(b=>b.title)`);
    assert.equal(marks.length, state.history.length + 1, 'every revision (and the new project)');
    const newest = state.history[0];
    assert.ok(marks.at(-1).includes('r' + newest.id) && marks.at(-1).includes(newest.actor) && /\b[A-Z][a-z]{2} \d{1,2}\b/.test(marks.at(-1)), 'who, what and when: ' + marks.at(-1));
    const older = state.history[2].id, idx = marks.findIndex(t => t.startsWith('r' + older + ' '));
    await press(`.tl-marks button:nth-child(${idx + 1})`, 'an older revision');
    await page.until(`new URLSearchParams(location.search).get('rev')==='${older}' && [...document.querySelectorAll('.tl-acts button')].some(b=>b.textContent==='Restore r${older}')`, 'revision ' + older + ' in 3D with Restore', 60000);
    const h0 = await head(TRAY);
    await pressText('.tl-acts button', 'Restore r' + older);
    await page.until(`!new URLSearchParams(location.search).has('rev')`, 'the restored revision as the current one', 60000);
    const h1 = await head(TRAY), s1 = await fetchJSON('/p/' + TRAY + '/history/state');
    assert.ok(h1 > h0 && /Restore revision/.test(s1.history[0].message), 'the new head restores ' + older + ': ' + s1.history[0].message);
  }],
  ['L3 the visited revision reads in full (who, when, what) on a desk and a phone, and the keyboard reads a mark before choosing it', async () => {
    await page.goto(url(TRAY)); await railOn(); await track('revisions');
    await page.until(`document.querySelectorAll('.tl-marks button').length>3`, 'the revisions', 15000);
    const state = await fetchJSON('/p/' + TRAY + '/history/state');
    const pick = state.history.slice(1).reduce((a, r) => (r.message.length > a.message.length ? r : a));          // (the longest message: the one a cut would hide)
    const titles = await js(`[...document.querySelectorAll('.tl-marks button')].map(b=>b.title)`), idx = titles.findIndex(t => t.startsWith('r' + pick.id + ' '));
    await press(`.tl-marks button:nth-child(${idx + 1})`, 'revision ' + pick.id);
    await page.until(`document.querySelector('.tl-label .tl-meta')?.textContent.startsWith('r${pick.id} ') && new URLSearchParams(location.search).get('rev')==='${pick.id}'`, 'revision ' + pick.id + ' visited', 60000);
    await W(800);
    for (const where of ['desk', 'phone']) {
      if (where === 'phone') { await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true }); await W(1200); }
      const l = await railLine();
      console.log('  ' + where + ': ' + l.meta + ' | ' + l.what);
      assert.ok(l.meta.includes('r' + pick.id) && l.meta.includes(pick.actor) && /\b[A-Z][a-z]{2} \d{1,2}\b/.test(l.meta), where + ': who and when: ' + l.meta);
      assert.equal(l.what, pick.message, where + ': what changed, in full');
      assert.ok(!l.metaCut && !l.whatCut && l.inside, where + ': nothing cut, inside the timeline: ' + JSON.stringify(l));
    }
    await desk();
    // the keyboard: Tab onto the next mark shows that revision's line (muted) before Enter chooses it; leaving the marks shows the visited one again
    await js(`document.querySelectorAll('.tl-marks button')[${idx}].focus()`); await key('Tab');
    const next = state.history.slice().reverse()[idx];          // (mark idx+1: r0 is mark 0)
    const peek = await railLine();
    assert.ok(peek.peek && peek.meta.startsWith('r' + next.id + ' ') && peek.what === next.message, 'the focused mark\'s line: ' + JSON.stringify(peek));
    await js(`document.activeElement.blur()`); await W(200);
    const back = await railLine();
    assert.ok(!back.peek && back.meta.startsWith('r' + pick.id + ' '), 'the visited revision\'s line again');
    await page.goto(url(TRAY));          // (back to the newest revision for the next tests)
  }],
  ['L3 Component track: only the revisions that changed the selected component', async () => {
    await page.goto(url(TRAY)); await railOn();
    await js(`BoardViewer.select('tray')`); await track('component');
    await page.until(`document.querySelector('.tl-tracks [data-track=component][aria-pressed=true]') && document.querySelectorAll('.tl-marks button').length>0`, 'the component\'s revisions', 15000);
    const titles = await js(`[...document.querySelectorAll('.tl-marks button')].map(b=>+b.title.match(/^r(\\d+)/)[1])`);
    const state = await fetchJSON('/p/' + TRAY + '/history/state'), changed = state.history.filter(r => r.changed.includes('tray')).map(r => r.id).sort((a, b) => a - b);
    assert.deepEqual(titles, changed, 'exactly the revisions whose changes name it');
    assert.ok(titles.length < state.history.length, 'fewer than all');
  }],
  ['L3 Features track: Edit opens the component\'s sheet; a size saved there is a new revision; Set end here rolls it back', async () => {
    await at(TRAY); await railOn();
    await js(`BoardViewer.select('slim-fl')`); await track('features');
    await page.until(`document.querySelectorAll('.tl-marks button').length>=3 && [...document.querySelectorAll('.tl-acts button')].some(b=>b.textContent==='Edit')`, 'the features and Edit', 20000);
    await pressText('.tl-acts button', 'Edit');
    await page.until(`document.querySelector('.component-sheet[open] .cs-feature')`, 'the component sheet', 15000);
    const f = await js(`(()=>{const d=[...document.querySelectorAll('.component-sheet .cs-feature')].find(x=>x.querySelector('.cs-param input'));if(!d)return null;d.open=true;const i=d.querySelector('.cs-param input');return {name:d.querySelector('summary').textContent,value:i.valueAsNumber};})()`);
    assert.ok(f, 'an editable size');
    const h0 = await head(TRAY);
    await js(`(()=>{const i=[...document.querySelectorAll('.component-sheet .cs-feature')].find(x=>x.open && x.querySelector('.cs-param input')).querySelector('.cs-param input');i.focus();i.select();})()`);
    await page.type(String(+(f.value + 0.1).toFixed(3))); await key('Enter');
    await page.until(`document.querySelector('.component-sheet .cs-status')?.textContent.includes('Edit')||document.querySelector('.component-sheet .cs-status')?.textContent==='Saved.'||/Saved/.test(document.querySelector('.component-sheet .cs-status')?.textContent||'')`, 'saved', 90000);
    assert.ok(await head(TRAY) > h0, 'the size edit made a new revision');
    await key('Escape');
    await page.until(`!document.querySelector('.component-sheet[open]')`, 'the sheet closed', 5000);
    const c0 = (await fetchJSON('/p/' + TRAY + '/history/component?id=slim-fl')).component, n = c0.features.length;
    const end = c0.tip === 1 ? n : 1;                                   // (a step that is not its end now: the first feature, or all of them)
    await press(`.tl-marks button:nth-child(${end + 1})`, 'feature ' + end);
    await page.until(`[...document.querySelectorAll('.tl-acts button')].some(b=>b.textContent==='Set end here')`, 'Set end here', 15000);
    const h1 = await head(TRAY);
    await pressText('.tl-acts button', 'Set end here');
    await newer(TRAY, h1, 'Set end here makes a new revision');
    const c = await fetchJSON('/p/' + TRAY + '/history/component?id=slim-fl');
    assert.equal(c.component.tip, end, 'the component now ends at feature ' + end);
  }],
  ['L3 the Inspector\'s History link opens this timeline in place (no other page); Add component and the Section tool are on the page', async () => {
    await page.goto(url(TRAY)); await railOn();
    await js(`BoardViewer.select('tray')`); await W(800);
    // (11 Dec: the Inspector is folded to its title line by default; a click on that line opens it, then its links are in reach)
    if (await js(`document.getElementById('panel').classList.contains('folded')`)) { await press('#panel .ph', 'the Inspector\'s title line'); await W(500); }
    const link = await js(`(()=>{const a=[...document.querySelectorAll('#panel a[href]')].find(a=>new URL(a.href).pathname.endsWith('/history'));if(!a)return null;a.scrollIntoView({block:'nearest'});const r=a.getBoundingClientRect(),c=[r.x+r.width/2,r.y+r.height/2],e=document.elementFromPoint(c[0],c[1]);return e&&a.contains(e)?c:'covered';})()`);
    assert.notEqual(link, 'covered', 'the History link is in reach (nothing covers it)');
    if (link) {
      await track('features'); await click(link[0], link[1]);
      await page.until(`document.querySelector('.tl-tracks [data-track=component][aria-pressed=true]')`, 'the Component track', 10000);
      assert.equal(await js('location.pathname'), '/p/' + TRAY + '/', 'still the project page');
    } else console.log('  (no History link in this Inspector)');
    assert.ok(await js(`[...document.querySelectorAll('#design-actions button')].some(b=>b.textContent==='Add component')`), 'Add component in Design');
    await press('#secb', 'the Section tool'); assert.equal(await js('BoardViewer.sec.on'), true, 'a section view'); await press('#secb');
  }],
  // (12 Dec: what the left panel creates or runs, besides downloading files, goes to the agent as a chip attached to the chat with a short
  // text) a face load is asked of the agent: ADD A LOAD attaches the request (the component, its
  // revision, its loads) and the start of the sentence; the panel itself makes no revision (until 12 Dec: a form here saved one)
  ['L3 Analysis: a face load on the selected component is asked of the agent in the chat (its chip and sentence); the panel makes no revision', async () => {
    await at(TRAY);
    await js(`BoardViewer.select('tray')`); await press('#rail [data-ws=analysis]', 'Analysis');
    await page.until(`document.getElementById('face-load-add')`, 'ADD A LOAD', 30000);
    assert.ok(await js(`!document.querySelector('#face-loads form')`), 'no form on the left');
    const h0 = await head(TRAY);
    await press('#face-load-add', 'ADD A LOAD');
    await page.until(`[...document.querySelectorAll('#chsn .tchip')].some(t=>/Add a load/.test(t.title) && /component tray/.test(t.title))`, 'its chip in the chat, naming the component', 10000);
    assert.match(await js(`document.getElementById('cht').value`), /I would like to add a load on .+: $/, 'the start of the sentence');
    assert.equal(await head(TRAY), h0, 'no new revision from the panel');
    await press('#rail [data-ws=design]', 'Design');
  }],
  ['L3 Analysis lists every load readably: an agent\'s point loads name their point and axes (never "undefined")', async () => {
    await page.goto(url(CAM));
    const st = await fetchJSON('/p/' + CAM + '/history/state');
    let target = null;
    for (const c of st.components) { const d = await fetchJSON('/p/' + CAM + '/history/component?id=' + encodeURIComponent(c.id) + '&rev=' + st.revision); if ((d.component.loads || []).some(l => !l.face)) { target = d.component; break; } }
    assert.ok(target, 'the fixture has a component with a point load');
    await js(`BoardViewer.select(${JSON.stringify(target.id)})`); await press('#rail [data-ws=analysis]', 'Analysis');
    await page.until(`document.querySelectorAll('#face-loads .face-load').length===${target.loads.length}`, 'its loads listed', 30000);
    const rows = await js(`[...document.querySelectorAll('#face-loads .face-load')].map(p=>p.firstChild.textContent)`);
    console.log('  ' + rows.join(' | '));
    assert.deepEqual(rows.filter(t => /undefined|null|NaN/.test(t)), [], 'no undefined anchor');
    for (const [i, l] of target.loads.entries()) {
      assert.ok(rows[i].startsWith(l.case + ' · '), 'its case');
      if (l.point) assert.ok(rows[i].includes('point (' + l.point.map(n => +n.toFixed(2)).join(', ') + ') mm'), 'its point: ' + rows[i]);
      if (l.forceFrame === 'world') assert.ok(rows[i].includes('world axes'), 'its force in world axes');
    }
    await press('#rail [data-ws=design]', 'Design');
  }],
  ['L3 crawl: no link on the project page leads to a retired page; every project page route is the project page or a file', async () => {
    await page.goto(url(TRAY));
    const hrefs = new Set();
    const collect = async () => (await js(`[...document.querySelectorAll('a[href]')].map(a=>a.href)`)).forEach(h => hrefs.add(h));
    for (const ws of ['design', 'analysis', 'assembly', 'manufacturing'])          /* (12 Dec: the BOM is in Manufacturing) */ {
      await js(`BoardViewer.setWs(${JSON.stringify(ws)})`); await W(2500); await collect();
      if (ws === 'manufacturing') {          // (12 Dec: the BOM is Manufacturing's All components; a one-route project like the tray opens on its route)
        await js(`document.querySelector('#method-tab-all')?.click()`);
        await page.until(`document.querySelector('#print-parts table.mfg-table[aria-label="All components"]') && document.querySelector('#bom-status .bom-review-line a[href]')`, 'All components with its records line', 60000);
        await collect();
      }
    }
    await js(`BoardViewer.setWs('design')`); await openBrief(); await collect(); await closeBrief();
    const own = [...hrefs].map(h => new URL(h)).filter(u => u.origin === new URL(base).origin);
    const retired = own.filter(u => /\/(brief|history)$/.test(u.pathname) || /cad-history/.test(u.pathname));
    assert.deepEqual(retired.map(u => u.pathname + u.search), [], 'links to the retired pages');
    assert.ok(own.some(u => u.pathname === '/p/' + TRAY + '/bom'), 'the review records (needs attention, resolved) are linked from the project page (the BOM)');
    const pages = [];
    for (const u of own) {
      if (/\.(pdf|step|dxf|stl|csv|zip|svg|png|jpe?g|mp4|mov|webm|gcode|3mf)(\?|$)|\/(drawing|manual)\.|\/media\/|\/history\/wiring\//.test(u.pathname + u.search)) continue;
      const r = await js(`fetch(${JSON.stringify(u.pathname + u.search)},{redirect:'manual'}).then(async r=>({s:r.status,t:r.type,ct:r.headers.get('content-type')||''}))`);
      if (/text\/html/.test(r.ct)) pages.push(u.pathname);
    }
    const known = new Set(['/', '/projects', '/p/' + TRAY + '/', '/workshop']);
    console.log('  ' + own.length + ' links; HTML pages: ' + [...new Set(pages)].join(', '));
    assert.deepEqual([...new Set(pages)].filter(p => !known.has(p) && !/\/p\/[^/]+\/bom$/.test(p) && !/manufacturing\/assembly-review$/.test(p)), [], 'no other page');
    // the server's GET routes of a project: the retired pages redirect to the project page; the HTML left is the project page, the phone's pairing
    // landing (a QR opens it) and the engineering review list that the BOM (and Activity's 'Needs attention') links to
    const routes = ['', 'brief', 'history', 'manufacturing', 'model', 'bom', 'connect', 'detail', 'questions', 'pending', 'chat', 'history/state', 'history/latest', 'manufacturing/state', 'manufacturing/destination'];
    const seen = {};
    for (const r of routes) seen[r || '(page)'] = await js(`fetch(${JSON.stringify('/p/' + TRAY + '/' + r)},{redirect:'manual'}).then(x=>x.type==='opaqueredirect'?'redirect':x.status+' '+(x.headers.get('content-type')||'').split(';')[0])`);
    console.log('  routes: ' + Object.entries(seen).map(([k, v]) => k + ' ' + v).join(' · '));
    for (const r of ['brief', 'history', 'manufacturing', 'model']) assert.equal(seen[r], 'redirect', '/' + r + ' redirects to the project page');
    assert.deepEqual(Object.entries(seen).filter(([, v]) => /html/.test(v)).map(([k]) => k).sort(), ['(page)', 'bom', 'connect'], 'the HTML routes');
  }],
  // ---- L4: the fold chevron ----
  ['L4 every workspace\'s left panel has its fold chevron at the right end of the header, the same icon and size', async () => {
    await at(TRAY);
    const seen = [];
    for (const ws of ['design', 'analysis', 'assembly', 'manufacturing']) {          // (12 Dec: no BOM workspace)
      await press(`#rail [data-ws=${ws}]`, ws); await W(1200);
      if (await js(`document.getElementById('tree').classList.contains('folded')`)) { await press('#tfold', 'the fold chevron'); await W(600); }          // (round 2: measure the panel unfolded: a click on the active workspace's icon folds it)
      assert.equal(await js(`document.getElementById('tree').classList.contains('folded')`), false, ws + ': the panel open');
      seen.push(await js(`(()=>{const t=document.getElementById('tree').getBoundingClientRect(),h=document.querySelector('#tree .th').getBoundingClientRect(),f=document.getElementById('tfold').getBoundingClientRect(),
        title=document.getElementById('wst').getBoundingClientRect();return {ws:${JSON.stringify(ws)},gap:Math.round(h.right-f.right),w:f.width,h:f.height,away:Math.round(f.left-title.right),path:document.querySelector('#tfold path').getAttribute('d')};})()`));
    }
    console.log('  ' + seen.map(s => s.ws + ' ' + s.gap + 'px from the edge').join(', '));
    for (const s of seen) { assert.ok(s.gap >= 0 && s.gap <= 16, s.ws + ': the chevron at the right end (' + s.gap + ' px)'); assert.ok(s.away > 40 || s.ws === 'design', s.ws + ': not next to the title'); }
    assert.equal(new Set(seen.map(s => s.w + 'x' + s.h + s.path)).size, 1, 'one icon, one size');
    await press('#rail [data-ws=design]');
  }],
  // ---- L5, L6, L7: Manufacturing and the BOM ----
  ['L5 Manufacturing: a method with no part shows the whole unit in X-ray; a method lights its parts with the rest in X-ray; All components lights every made part', async () => {
    await page.goto(url(TRAY)); await installReader(page);
    const solid = {}; for (const id of ['tray', 'slim-fc']) { const q = await anchorOf(id); if (q) solid[id] = [q, await pixel(q)]; }
    assert.ok(Object.keys(solid).length, 'a part in view');
    await press('#rail [data-ws=manufacturing]', 'Manufacturing');
    await page.until(`document.querySelector('#method-tab-cnc')`, 'the methods', 30000);
    // (11 Dec: PCBs are one of the main manufacturing methods, and users can add others) the making methods only: the builder's own, PCB with them,
    // from the server's list
    const methods = (await fetchJSON('/p/' + TRAY + '/manufacturing/methods')).methods;
    assert.deepEqual(methods.filter(m => !m.own).map(m => m.name), ['3D printing', 'Laser cutting', 'Bending', 'CNC milling', 'PCB'], 'the builder\'s own methods');
    assert.deepEqual(await js(`[...document.querySelectorAll('#ws-manufacturing [role=tab]')].map(b=>b.textContent)`), ['All components', ...methods.map(m => m.name)], 'All components (12 Dec: the BOM), then the making methods');
    // (13 Dec, the new layout: the dock's title names the method; later that day its suppliers under its card)
    await press('#method-tab-cnc', 'CNC milling'); await page.until(`document.getElementById('print-summary').textContent.includes('CNC') && document.querySelector('#ws-manufacturing .mfg-makers h4')?.textContent==='Suppliers'`, 'the CNC list and its suppliers', 30000); await W(800);
    assert.deepEqual(await js(`BoardViewer.lit()`), [], 'CNC milling has no part: nothing drawn solid');
    // (11 Dec) the drawn result: a part whose solid colour is far from the ghost's grey changes a lot (the tray, 115); a light grey insert (slim-fc, 19) barely does, so the
    // state above says which parts are ghosts and the pixels show the ghosts were drawn
    const drawn = []; for (const [id, [, before]] of Object.entries(solid)) { const q = await anchorOf(id), now = await pixel(q); const d = rgbDistance(before, now); console.log('  CNC, ' + id + ': ' + before + ' -> ' + now + ' (' + Math.round(d) + ')'); drawn.push(d); }
    assert.ok(drawn.some(d => d >= 25), 'the unit drawn see-through (X-ray): ' + drawn.map(Math.round));
    assert.equal(await js(`document.getElementById('method-tab-cnc').dataset.count`), '0', 'its card counts none');
    await press('#method-tab-printing', '3D printing'); await page.until(`document.getElementById('print-summary').textContent.includes('3D')`, 'the printing panel', 30000); await W(800);
    const lit = await pixel(await anchorOf('tray'));
    assert.ok(lit[0] > 150 && lit[0] > lit[2] + 60, 'a printed part lit (orange): ' + lit);
  }],
  ['L5 All components (12 Dec: the BOM) lights only the made components: the camera mount\'s bought parts, in the table, stay in X-ray', async () => {
    await page.goto(url(CAM) + '#ws=manufacturing');
    await page.until(`document.querySelector('#method-tab-all')`, 'the methods', 30000);
    await press('#method-tab-all', 'All components');
    await page.until(`document.getElementById('print-title').textContent==='Components' && document.querySelector('#print-parts table.mfg-table[aria-label="All components"]')`, 'All components', 60000);
    const rows = (await fetchJSON('/p/' + CAM + '/manufacturing/state')).rows;
    const made = rows.filter(r => r.method || !/^\s*purchased/i.test(r.process || '')).map(r => r.id).sort();
    const lit = (await js(`BoardViewer.lit()`)).sort();
    assert.deepEqual(lit, made, 'lit: the made components only');
    assert.ok(rows.length > made.length, 'the fixture has bought parts');
    assert.ok(await js(`[...document.querySelectorAll('#print-parts tr.mfg-row')].filter(r=>r.querySelector('.mfg-how')?.textContent==='Bought').reduce((s,r)=>s+JSON.parse(r.querySelector('button[data-members]')?.dataset.members||'[]').length,0)===${rows.length - made.length}`), 'the bought ones are in the table, said Bought');
  }],
  // (14 Dec: a part's drawing and files are in its Inspector, as the board's; the review: the Inspector read 'plate' in the camera mount's
  // bought index plunger, 'nickel-plated pin', and linked a DXF the server does not have, a 404) a part's Inspector offers the files its Manufacturing
  // row offers (a bought part is never cut: no DXF), and its drawing opens in the browser (view=inline)
  ['L5 a bought part\'s Inspector: its drawing (opened in the browser) and STEP, never a DXF; the same files as its Manufacturing row', async () => {
    await page.goto('about:blank', 'true'); await page.goto(url(CAM) + '#ws=design');
    const plunger = await js(`(p=>p&&{role:p.role,drawing:!!p.drawingAvailable,words:[p.manufacturing?.process,p.manufacturing?.material].join(' ')})(BoardViewer.parts.find(p=>p.id==='index-plunger'))`);
    assert.ok(plunger && plunger.role === 'bought' && plunger.drawing && /plate/i.test(plunger.words), 'the fixture: a bought part whose words say plate: ' + JSON.stringify(plunger));
    await js(`BoardViewer.select('index-plunger')`); await W(800);
    const links = await js(`[...document.querySelectorAll('#pb .part-files a')].map(a=>({label:a.textContent.trim(),href:a.getAttribute('href'),download:a.hasAttribute('download'),tab:a.target}))`);
    assert.deepEqual(links.map(l => l.label), ['Drawing PDF', 'STEP', 'History'], 'its drawing, its STEP, no DXF: ' + JSON.stringify(links));
    const pdf = new URL(links[0].href, base);
    assert.ok(pdf.pathname === '/p/' + CAM + '/history/drawing.pdf' && pdf.searchParams.get('view') === 'inline' && links[0].tab === '_blank', 'the drawing opens in the browser: ' + links[0].href);
    await js(`BoardViewer.setWs('manufacturing')`);
    await page.until(`document.querySelector('#method-tab-all')`, 'the methods', 30000);
    if (!(await js(`document.getElementById('manufacturing-panel').dataset.method==='all'`))) await press('#method-tab-all', 'All components');
    await page.until(`document.querySelector('#print-parts table.mfg-table[aria-label="All components"]')`, 'All components', 60000);
    const row = await js(`(()=>{const r=[...document.querySelectorAll('#print-parts tr.mfg-row')].find(r=>JSON.parse(r.querySelector('button[data-members]')?.dataset.members||'[]').includes('index-plunger'));
      return r?[...r.querySelectorAll('.mfg-files a[download]')].map(a=>({label:a.textContent.trim(),href:a.getAttribute('href')})):null;})()`);
    assert.deepEqual(links.filter(l => l.download).map(({ label, href }) => ({ label, href })), row, 'the Inspector\'s files are its Manufacturing row\'s');
    await js(`BoardViewer.setWs('design')`); await W(400);
  }],
  ['L6 the delivery destination (13 Dec: a method\'s suppliers, in Settings at Workshop, keep their one line; All components\' overview has none, no catalog shop list), its pencil opening Settings at Delivery; the method follows it', async () => {
    // (13 Dec: the overview is the cost and the delivery time, nothing more)
    await at(CAM);
    // (12 Dec: the test before ends in Manufacturing; a press on the active workspace's rail icon would fold its panel)
    if (await js(`BoardViewer.ws()`) !== 'manufacturing') await press('#rail [data-ws=manufacturing]', 'Manufacturing');
    await page.until(`document.querySelector('#method-tab-all') && !document.querySelector('#ws-manufacturing [data-shop=workspace]').inert`, 'the methods', 60000);
    if (await js(`document.getElementById('tree').classList.contains('folded')`)) await press('#tfold', 'the fold chevron');
    if (!(await js(`document.getElementById('manufacturing-panel').dataset.method==='all'`))) await press('#method-tab-all', 'All components');
    await page.until(`document.querySelector('#print-parts table.mfg-table[aria-label="All components"]')`, 'All components', 60000);
    // (the History line under the table, 'Resolved records', shares the delivery line's look: it is not a delivery line)
    assert.ok(await js(`!document.querySelector('#ws-manufacturing .shop-destination,#mfg-dock .shop-destination:not(.bom-review-line),.bom-catalogs,.catalog-list')`), 'All components: no delivery line, no catalog shop list');
    const openLaser = async () => {
      await page.until(`document.querySelector('#method-tab-laser') && !document.querySelector('#ws-manufacturing [data-shop=workspace]').inert`, 'the methods, ready', 60000);
      if (!(await js(`document.getElementById('manufacturing-panel').dataset.method==='laser'`))) await press('#method-tab-laser', 'Laser cutting');
      await page.until(`document.querySelector('#ws-manufacturing .mfg-makers .mfg-tool')`, 'the suppliers under the card (13 Dec, later: who makes it, the manufacturers or the machines)', 30000);
      await press('#ws-manufacturing .mfg-makers .mfg-tool', 'a supplier\'s settings');
      await page.until(`document.querySelector('dialog[open] .mfg-sheet .shop-destination .ib')`, 'the suppliers\' pop-up with its delivery line', 30000);
    };
    await openLaser();
    const before = (await fetchJSON('/p/' + CAM + '/manufacturing/destination')).destination;
    const want = before.buyerType === 'business' ? 'individual' : 'business';
    await press('dialog[open] .mfg-sheet .shop-destination .ib', 'the destination\'s edit button');
    const DEST = '#set-panel-delivery';          // (11 Dec evening: the delivery location belongs in the settings: Settings at its Delivery tab)
    await page.until(`document.querySelector('dialog.setp[open] ${DEST}:not([hidden])') && document.activeElement===document.querySelector('${DEST} select')`, 'Settings at Delivery, its country focused', 15000);
    // (round 2) chosen by the keyboard as a person does: type-ahead on the focused country, Tab to 'Buying as', type-ahead; then Save with the pointer
    // (11 Dec) type-ahead forgets the letters after about a second: a slow moment split 'Germany' into 'Germ' + 'any' (Andorra); 'Ger' is enough, again after a pause if needed
    if (!(await js(`document.querySelector('${DEST} select').value`))) for (let i = 0; i < 3 && (await js(`document.querySelector('${DEST} select').value`)) !== 'DE'; i++) { if (i) await W(1200); for (const k of 'Ger') await key(k); }
    await key('Tab'); await key('Tab'); await key('Tab');
    assert.equal(await js(`document.activeElement===document.querySelectorAll('${DEST} select')[1]`), true, 'Tab reaches Buying as');
    await key(want === 'business' ? 'B' : 'I');
    assert.equal(await js(`document.querySelectorAll('${DEST} select')[1].value`), want, 'type-ahead chose ' + want);
    if (!before.country) assert.equal(await js(`document.querySelector('${DEST} select').value`), 'DE', 'type-ahead chose Germany');
    await pressText(DEST + ' button', 'SAVE');
    const label = want === 'business' ? 'Business' : 'Individual';
    await page.until(`/Saved/.test(document.querySelector('${DEST} [role=status]')?.textContent||'')`, 'saved', 30000);
    await key('Escape'); await page.until(`!document.querySelector('dialog.setp')`, 'Settings closed', 8000);
    const saved = await fetchJSON('/p/' + CAM + '/manufacturing/destination');
    assert.equal(saved.destination.buyerType, want, 'saved for the project');
    // (a saved destination draws Manufacturing again: the method's pop-up, opened again, says the new destination in its one line)
    await closeSheetIfOpen(); await openLaser();
    await page.until(`document.querySelector('dialog[open] .mfg-sheet .shop-destination strong')?.textContent.endsWith(${JSON.stringify(label)})`, 'the new destination in the method\'s line', 30000);
    assert.ok(await js(`document.querySelectorAll('dialog[open] .mfg-sheet .shop-destination').length===1`), 'one delivery line');
    assert.equal(await js(`[...document.querySelectorAll('dialog[open] .mfg-sheet summary')].some(s=>/^(Deliver|Set delivery)/.test(s.textContent))`), false, 'no fold-open delivery form in a method');
    await closeSheetIfOpen();
  }],
  // ---- the board ----
  ['the board: its title and brief line, the brief pop-up, its timeline\'s Project track, and its old brief and history links', async () => {
    await page.goto(board + '?brief=open');
    await page.until(`document.getElementById('project-brief-drawer')?.open`, 'the board\'s brief pop-up', 30000);
    assert.ok(/Folding Board/i.test(await js(`document.querySelector('header h1').textContent`)), 'the board title');
    await closeBrief();
    assert.ok((await js(`document.getElementById('brief-line').textContent`)).length > 10, 'the board\'s brief line');
    await railOn(); await track('revisions');
    await page.until(`document.querySelectorAll('.tl-marks button').length>1 && /^r\\d+ · .+ · .+ · /.test(document.querySelector('.tl-marks button').title)`, 'the board\'s revisions with who and when', 30000);
  }],
  ['L3 the board keeps its CAD history: an older revision with who and when, Restore and Open in 3D; its component\'s features and solid at that revision; its sheet with the assembly steps; the old URL lands there', async () => {
    const B = '/p/folding-board/';
    await page.goto(board); await railOn(); await track('revisions');
    await page.until(`document.querySelectorAll('.tl-marks button').length>2`, 'the board\'s revisions', 30000);
    const state = await fetchJSON(B + 'history/state');
    const shown = +(await js(`document.querySelector('.tl-marks button[aria-current=true]').title.match(/^r(\\d+)/)[1]`));          // (the revision the board's 3D draws)
    const older = state.history.find((r, i) => i >= 1 && r.id !== shown && r.id !== state.head);
    assert.ok(older, 'the board has an older revision than the one it draws');
    const titles = await js(`[...document.querySelectorAll('.tl-marks button')].map(b=>b.title)`), idx = titles.findIndex(t => t.startsWith('r' + older.id + ' '));
    assert.ok(idx >= 0, 'r' + older.id + ' on the Project track');
    await press(`.tl-marks button:nth-child(${idx + 1})`, 'revision ' + older.id);
    await page.until(`[...document.querySelectorAll('.tl-acts button')].some(b=>b.textContent==='Restore r${older.id}') && document.querySelector('.tl-acts a[href$="/history/guide?rev=${older.id}"]')`, 'Restore and Open in 3D for r' + older.id, 20000);
    const l = await railLine();
    assert.ok(l.meta.startsWith('r' + older.id + ' ') && l.meta.includes(older.actor) && l.what === older.message && !l.metaCut && !l.whatCut, 'who, when and what: ' + JSON.stringify(l));
    // its features at that revision: the timeline reads that revision, the 3D shows the component as it was then, the sheet lists them read only
    const list = await fetchJSON(B + 'history/timeline?rev=' + older.id), part = list.parts.find(p => p.id === 'P0') || list.parts.find(p => p.steps > 2);
    assert.ok(part, 'a component with features at r' + older.id);
    await js(`BoardViewer.select(${JSON.stringify(part.id)})`);          // (choosing by clicking parts and rows is check_ux_tree's and check_ux_selection's)
    page.requests.length = 0;
    await track('features');
    await page.until(`document.querySelector('.tl-acts .tl-rev')?.textContent==='r${older.id}' && document.querySelectorAll('.tl-marks button').length===${part.steps + 1}`, 'r' + older.id + '\'s features of ' + part.id, 30000);
    for (let t = 0; t < 40 && !page.requests.some(r => r.url.includes('/history/preview?') && r.url.includes('rev=' + older.id) && r.url.includes('part=' + encodeURIComponent(part.id))); t++) await W(250);
    assert.ok(page.requests.some(r => r.url.includes('/history/preview?') && r.url.includes('rev=' + older.id)), 'the 3D reads ' + part.id + '\'s solid at r' + older.id);
    await pressText('.tl-acts button', 'Features');
    await page.until(`document.querySelector('.component-sheet[open] .cs-feature')`, 'the component sheet', 20000);
    const comp = (await fetchJSON(B + 'history/component?id=' + encodeURIComponent(part.id) + '&rev=' + older.id)).component;
    const sheet = await js(`({head:document.querySelector('.component-sheet .cs-head small').textContent,features:document.querySelectorAll('.component-sheet .cs-feature').length,inputs:document.querySelectorAll('.component-sheet .cs-param input').length,
      steps:[...document.querySelectorAll('.component-sheet .cs-moves a')].map(a=>a.getAttribute('href'))})`);
    assert.equal(sheet.features, comp.features.length, 'its features at r' + older.id);
    assert.ok(sheet.head.includes('r' + older.id) && /read only/.test(sheet.head) && sheet.inputs === 0, 'read only: ' + sheet.head);
    if (comp.moves?.length) {
      assert.ok(sheet.steps.length > 0, 'its assembly steps');
      assert.ok(sheet.steps.every(h => h.startsWith(B + 'history/guide?rev=' + older.id + '#') && /ws=assembly/.test(h) && /chapter=\d+/.test(h)), 'each step opens r' + older.id + '\'s fitting: ' + sheet.steps[0]);
    }
    await key('Escape'); await page.until(`!document.querySelector('.component-sheet[open]')`, 'the sheet closed', 5000);
    // Restore: a new revision that brings r<older> back (on this scratch copy)
    await track('revisions');
    await page.until(`[...document.querySelectorAll('.tl-acts button')].some(b=>b.textContent==='Restore r${older.id}')`, 'Restore r' + older.id + ' again', 20000);
    const h0 = state.head;
    await pressText('.tl-acts button', 'Restore r' + older.id);
    for (let t = 0; t < 120 && (await fetchJSON(B + 'history/state')).head <= h0; t++) await W(500);
    const s1 = await fetchJSON(B + 'history/state');
    assert.ok(s1.head > h0 && s1.history[0].message === 'Restore revision ' + older.id, 'the board\'s new head restores r' + older.id + ': ' + s1.history[0].message);
    await page.until(`document.querySelector('.tl-acts a[href$="/history/guide?rev=${s1.head}"]')`, 'Open the restored revision in 3D', 20000);
    // the retired page's URL for that revision and one of its features: the board's page, that revision's feature
    const feature = comp.features[Math.min(2, comp.features.length - 1)];
    await page.goto(base + B + 'history?rev=' + older.id + '&part=' + encodeURIComponent(part.id) + '&feature=' + encodeURIComponent(feature.id));
    assert.equal(await js('location.pathname'), B, 'the board\'s page');
    await railOn(true);
    await page.until(`document.querySelector('.tl-tracks [data-track=features][aria-pressed=true]') && document.querySelector('.tl-acts .tl-rev')?.textContent==='r${older.id}' && [...document.querySelectorAll('.tl-marks button')].findIndex(b=>b.getAttribute('aria-current')==='true')===${comp.features.indexOf(feature) + 1}`, 'r' + older.id + '\'s ' + feature.id, 30000);
  }],
  ['L3 Open in 3D shows the whole board at an older revision; that page\'s title leads back to the revision on the board\'s timeline', async () => {
    await page.goto(board); await railOn(); await track('revisions');
    await page.until(`document.querySelectorAll('.tl-marks button').length>2`, 'the board\'s revisions', 30000);
    const shown = +(await js(`document.querySelector('.tl-marks button[aria-current=true]').title.match(/^r(\\d+)/)[1]`)), state = await fetchJSON('/p/folding-board/history/state');
    const older = state.history.find((r, i) => i >= 1 && r.id !== shown && r.id !== state.head && /^Published model/.test(r.message)) || state.history.find((r, i) => i >= 1 && r.id !== shown);
    const titles = await js(`[...document.querySelectorAll('.tl-marks button')].map(b=>b.title)`);
    await press(`.tl-marks button:nth-child(${titles.findIndex(t => t.startsWith('r' + older.id + ' ')) + 1})`, 'revision ' + older.id);
    await page.until(`document.querySelector('.tl-acts a[href$="/history/guide?rev=${older.id}"]')`, 'Open r' + older.id + ' in 3D', 20000);
    await js(`window.__uxOld=1`);
    await press(`.tl-acts a[href$="/history/guide?rev=${older.id}"]`, 'Open r' + older.id + ' in 3D');
    await page.until(`!window.__uxOld && document.readyState==='complete' && window.BoardViewer?.ready && BoardViewer.parts.length`, 'the board at r' + older.id + ' (built from its saved solids)', 420000);
    const t = await js(`(()=>{const a=document.querySelector('header h1 a');return a?{text:a.textContent,href:a.getAttribute('href')}:null;})()`);
    assert.ok(t && t.text.endsWith('r' + older.id), 'the page names its revision: ' + JSON.stringify(t));
    assert.equal(t.href, '/p/folding-board/#ws=design&timeline=project&trev=' + older.id, 'and links back to it on the timeline');
    await js(`window.__uxOld=1`);
    await press('header h1 a', 'the title');
    await page.until(`!window.__uxOld && location.pathname==='/p/folding-board/' && window.BoardViewer?.ready && document.querySelector('.tl-label .tl-meta')?.textContent.startsWith('r${older.id} ') && [...document.querySelectorAll('.tl-acts button')].some(b=>b.textContent==='Restore r${older.id}')`, 'r' + older.id + ' on the board\'s timeline, with Restore', 180000);
  }],
  ['L3 the board adds a component from its timeline\'s Project track, as its retired history page could: a new revision there, which opens whole in 3D', async () => {
    await page.goto(board); await railOn(); await track('revisions');
    const h0 = (await fetchJSON('/p/folding-board/history/state')).head, name = 'Layout check bracket ' + h0;
    await page.until(`[...document.querySelectorAll('.tl-acts button')].some(b=>b.textContent==='Add component')`, 'Add component on the Project track', 20000);
    assert.equal(await js(`document.getElementById('design-actions').hidden`), true, 'no extra row in the board\'s Design panel (its Inspector keeps its height)');
    await pressText('.tl-acts button', 'Add component');
    await page.until(`document.querySelector('dialog[open][aria-label="Add component"]') && document.activeElement?.tagName==='INPUT'`, 'the Add component dialog, its name focused', 5000);
    await page.type(name);
    await pressText('dialog[open] button', 'Create component');
    for (let t = 0; t < 120 && (await fetchJSON('/p/folding-board/history/state')).head <= h0; t++) await W(500);
    const s1 = await fetchJSON('/p/folding-board/history/state');
    assert.equal(s1.history[0].message, 'Create ' + name, 'the new revision');
    await page.until(`document.querySelector('.tl-tracks [data-track=revisions][aria-pressed=true]') && document.querySelector('.tl-acts a[href$="/history/guide?rev=${s1.head}"]') && document.querySelector('.tl-label .tl-meta')?.textContent.startsWith('r${s1.head} ')`, 'r' + s1.head + ' on the Project track, with Open in 3D', 20000);
  }]
];
// UX_ONLY=<regex>: only the tests whose name matches; a failing test leaves a screenshot (UI_SCREENSHOTS) named after it
const only = process.env.UX_ONLY ? new RegExp(process.env.UX_ONLY) : null;
const run = tests.filter(([name]) => !only || only.test(name)).map(([name, fn]) => [name, async () => {
  try { await fn(); } catch (error) { await page.shot('fail-' + name.slice(0, 40).replace(/[^a-z0-9]+/gi, '-')).catch(() => {}); throw error; }
}]);
try { process.exitCode = await runTests(page, run) ? 1 : 0; }
finally { await page.close(); }
