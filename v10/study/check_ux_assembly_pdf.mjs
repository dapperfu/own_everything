// The board's assembly PDF from a revision's Assembly guide (12 Dec: Download assembly PDF did not download, even opened in a new tab; measured:
// 91 to 100 s per kit variant, built while the request waited, and the page showed nothing). With real pointer input on a revision's guide
// (/p/folding-board/history/guide?rev=<newest>), at 1440x900:
//   PDF1 the link names the revision's PDF of the kit in view; looking at it starts no build (a check or a visit never costs a 100 s build)
//   PDF2 a click while it is not ready: the link says 'Preparing PDF…' (or 'PDF queued…') with its progress, the progress moves, and the download
//        starts by itself when it is ready; the link reads 'Download assembly PDF' again
//   PDF3 the link opened by itself (a new tab: the same request a tab sends) is a small page that waits, shows the progress (Gabarito title, JetBrains
//        Mono 300 body, white by default, dark with the dashboard's dark theme) and downloads the PDF when it is ready
//   PDF4 a ready PDF is served at once (under 2.5 s, a whole PDF) and a click downloads it at once, natively, with no 'Preparing'
//   PDF5 (12 Dec, the checker of this lane: "a project's PDF link opened in a new tab still waits synchronously, with no waiting page"; "the project
//        route ignores the new &name") a project's own PDF link opened by itself in a tab: the same waiting page while it is made, then the download,
//        saved under the link's own name
//   PDF6 (12 Dec, the checker again: "a Cmd-click (or middle-click) on a revision's 'Download assembly PDF' link that is not ready opens no tab and
//        shows nothing for the whole build") while it is made, Cmd-click (Ctrl-click off a Mac), a middle click and 'Open link in new tab' each open a
//        new tab on the waiting page and the guide stays; on a Mac, Ctrl-click is the right-click (its menu, nothing opened). PDF6b: each of those tabs
//        downloads the PDF by itself when it is ready
//   PDF7 ready: Cmd-click and a middle click download it at once from the guide; 'Open link in new tab' downloads it at once in that tab
// 'Open link in new tab' is the browser's own new tab on the link's address (Target.createTarget): headless Chrome draws no right-click menu. A new tab's
// page is read in that tab. When every variant of the newest revision is ready already (the dashboard prepares them in the background after a change),
// PDF2, PDF3 and PDF6 cannot be seen and say so; PDF1, PDF4 and PDF7 still run.
//   node v10/study/check_ux_assembly_pdf.mjs <scratch-dashboard-url>          (never :8765; every test also asserts zero page exceptions)
import assert from 'node:assert/strict';
import { mkdtemp } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { CMD, CTRL, FIXTURES, args, launch, mac, runTests, sleep } from './ux_cdp.mjs';

const { base } = args('check_ux_assembly_pdf.mjs');
const BUILD_LIMIT = +(process.env.UX_PDF_LIMIT || 420) * 1000;          // (one build is about 100 s on a quiet Mac; another may be queued before it)
const READY = `window.BoardViewer && BoardViewer.ready && BoardViewer.ws()==='assembly' && !document.getElementById('ws-assembly').classList.contains('waiting') && BoardViewer.assemblyState()`;
const VARIANTS = ['mine-frame', 'mine-plain', 'public-frame', 'public-plain'];
const get = async (path, headers = {}) => { const r = await fetch(base + path, { headers }); return { status: r.status, type: r.headers.get('content-type') || '', body: r.headers.get('content-type')?.includes('json') ? await r.json() : null }; };
const status = async (rev, v) => (await get(`/p/folding-board/history/manual.pdf?rev=${rev}&variant=${v}&status=1`)).body;

const revision = (await get('/p/folding-board/history/latest')).body.revision;
const states = Object.fromEntries(await Promise.all(VARIANTS.map(async v => [v, (await status(revision, v)).state])));
const cold = VARIANTS.find(v => states[v] !== 'ready' && states[v] !== 'building' && states[v] !== 'queued') || null;
const variant = cold || 'mine-frame';
const [kit, rear] = variant.split('-');
console.log(`  r${revision}: ${JSON.stringify(states)}; the guide's variant: ${variant}${cold ? ' (not ready: the whole flow)' : ' (every PDF ready: PDF2 and PDF3 cannot be seen)'}`);

const downloads = await mkdtemp(join(tmpdir(), 'ux-pdf-'));
const page = await launch({ width: 1440, height: 900 });
const tab = await launch({ width: 1000, height: 700 });
for (const p of [page, tab]) {
  p.began = [];
  p.listeners.push(m => { if (m.method === 'Page.downloadWillBegin') p.began.push({ url: m.params.url, name: m.params.suggestedFilename, t: Date.now() }); });
  await p.send('Page.setDownloadBehavior', { behavior: 'allow', downloadPath: downloads });
}
const { js, until } = page;
// (PDF6, PDF7) every tab the guide's browser opens, and every download, whichever tab starts it (its frame: the guide's page, or that tab's own)
const opened = new Map(), saved = [];
page.listeners.push(m => {
  if ((m.method === 'Target.targetCreated' || m.method === 'Target.targetInfoChanged') && m.params.targetInfo.type === 'page') opened.set(m.params.targetInfo.targetId, { ...(opened.get(m.params.targetInfo.targetId) || {}), ...m.params.targetInfo });
  if (m.method === 'Browser.downloadWillBegin') saved.push({ frame: m.params.frameId, url: m.params.url, name: m.params.suggestedFilename, t: Date.now() });          // (the guide's own)
});
await page.send('Target.setDiscoverTargets', { discover: true });
await page.send('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: downloads, eventsEnabled: true });          // (every tab's download into the check's folder)
const self = (await page.send('Target.getTargetInfo')).targetInfo.targetId;
async function tabSession(targetId) {          // a tab, through a session of its own: its downloads join `saved` (its frame), its page is read in it
  const { sessionId } = await page.send('Target.attachToTarget', { targetId, flatten: false });
  let n = 0; const wait = new Map();
  page.listeners.push(m => {
    if (m.method !== 'Target.receivedMessageFromTarget' || m.params.sessionId !== sessionId) return;
    const x = JSON.parse(m.params.message);
    if (x.id && wait.has(x.id)) { wait.get(x.id)(x); wait.delete(x.id); return; }
    if (x.method === 'Page.downloadWillBegin') saved.push({ frame: targetId, url: x.params.url, name: x.params.suggestedFilename, t: Date.now() });
  });
  const call = (method, params = {}) => new Promise(res => { const i = ++n; wait.set(i, res); page.send('Target.sendMessageToTarget', { sessionId, message: JSON.stringify({ id: i, method, params }) }); });
  await call('Page.enable');
  return {
    call,
    async read(want = /^Assembly PDF/, tries = 40) {          // its title and its words once it has loaded (the waiting page's, when `want` is its title)
      let v = null;
      for (let t = 0; t < tries; t++) {
        v = (await call('Runtime.evaluate', { expression: `document.readyState==='complete'?{title:document.title,state:document.getElementById('state')?.textContent||''}:null`, returnByValue: true })).result?.result?.value || v;
        if (v && want.test(v.title)) return v;
        await sleep(250);
      }
      return v;
    }
  };
}
const WAYS = [[mac ? 'Cmd-click' : 'Ctrl-click', { modifiers: CMD }], ['a middle click', { button: 'middle' }], ['\'Open link in new tab\'', null]];
async function openWay(how) {          // one way of opening the link: the tab it opened on the link's address (null: none), with its session; the downloads since
  const b = await js(`(()=>{const a=document.getElementById('as-pdf');a.scrollIntoView({block:'center'});const r=a.getBoundingClientRect();window.__menu=0;
    if(!window.__menuOn){window.__menuOn=1;a.addEventListener('contextmenu',()=>window.__menu++);}return {x:r.left+Math.min(40,r.width/2),y:r.top+r.height/2,abs:a.href,at:location.href};})()`);
  const before = new Set(opened.keys()), d0 = saved.length, t0 = Date.now();
  let tab = null, S = null;
  if (how) {
    await page.click(b.x, b.y, how);
    for (let t = 0; t < 20 && !tab; t++) { tab = [...opened.values()].find(x => !before.has(x.targetId) && x.url.includes(url.slice(1))) || null; if (!tab) await sleep(250); }
    if (tab) S = await tabSession(tab.targetId);
  } else {          // ('Open link in new tab': the browser's own new tab on the link's address; its session first, so its download is seen however soon it starts)
    tab = await page.send('Target.createTarget', { url: 'about:blank', background: true });
    S = await tabSession(tab.targetId);
    await S.call('Page.navigate', { url: b.abs });
  }
  return { tab, S, d0, t0, menu: await js('window.__menu'), stayed: await js('location.href') === b.at };
}
const cmdTabs = [];
const link = () => js(`(()=>{const a=document.getElementById('as-pdf'),r=a.getBoundingClientRect();return {href:a.getAttribute('href'),text:a.textContent.trim(),busy:a.getAttribute('aria-busy'),
  download:a.getAttribute('download'),target:a.getAttribute('target'),
  shown:r.width>0&&r.height>0,note:document.getElementById('as-pdf-note')?.hidden===false?document.getElementById('as-pdf-note').textContent:''};})()`);
const press = async () => {
  const b = await js(`(()=>{const a=document.getElementById('as-pdf');a.scrollIntoView({block:'center'});const r=a.getBoundingClientRect();return {x:r.left+Math.min(40,r.width/2),y:r.top+r.height/2};})()`);
  await page.click(b.x, b.y);
};
const url = `/p/folding-board/history/manual.pdf?rev=${revision}&variant=${variant}`;
let building = false, loaded = false;

const tests = [
  ['PDF1 the link names this revision\'s PDF of the kit in view; looking at it starts no build', async () => {
    await page.goto(`${base}/p/folding-board/history/guide?rev=${revision}#ws=assembly&kit=${kit}&rear=${rear}&chapter=1&step=0&theme=light`, READY);
    await sleep(1500);
    const l = await link();
    assert.ok(l.shown, 'the link is shown');
    assert.ok(l.href && l.href.startsWith(url), 'its address: ' + l.href);
    loaded = true;
    if (states[variant] === 'idle') {          // (one that is already on its way may finish meanwhile: only an idle one shows that looking starts nothing)
      assert.equal(l.text, 'Download assembly PDF', 'its words');
      await sleep(3000);
      const s = await status(revision, variant);
      assert.equal(s.state, 'idle', 'nothing started by looking: ' + JSON.stringify(s));
    }
  }],
  ['PDF2 a click while it is not ready: "Preparing PDF…" with its progress, the progress moves, and the download starts by itself when it is ready', async () => {
    if (!cold) { console.log('  (not seen: every variant of r' + revision + ' is ready)'); return; }
    page.began.length = 0;
    await press();
    await until(`document.getElementById('as-pdf').getAttribute('aria-busy')==='true' && /^(Preparing PDF…|PDF queued…)/.test(document.getElementById('as-pdf').textContent)`, 'the link says it is being prepared', 8000);
    building = true;
    const s = await status(revision, variant);
    assert.ok(['queued', 'building'].includes(s.state), 'the dashboard makes it: ' + JSON.stringify(s));
    const seen = new Set();
    for (let t = 0; t < 60 && seen.size < 3; t++) { const l = await link(); if (l.busy === 'true') seen.add(l.text); await sleep(1000); }
    assert.ok(seen.size >= 2, 'its progress moves on the link: ' + JSON.stringify([...seen]));
    await page.shot('pdf_preparing_1440_light');
  }],
  ['PDF6 while it is made, Cmd-click (Ctrl-click off a Mac), a middle click and \'Open link in new tab\' each open a new tab on the waiting page; the guide stays', async () => {
    if (!cold) { console.log('  (not seen: every variant of r' + revision + ' is ready)'); return; }
    const l = await link();
    assert.ok(l.download === null && l.target === '_blank', 'while it is made, a link to a new tab with no download attribute (that made a new tab a download that waited for the build): ' + JSON.stringify(l));
    for (const [way, how] of WAYS) {
      const o = await openWay(how);
      assert.ok(o.tab, way + ': a new tab on the link\'s address');
      const p = await o.S.read();
      assert.ok(p && p.title === 'Assembly PDF r' + revision && /^(Preparing PDF…|PDF queued)/.test(p.state), way + ': the tab shows the waiting page with its progress: ' + JSON.stringify(p));
      assert.ok(o.stayed, way + ': the guide stays where it was');
      assert.ok(!saved.slice(o.d0).some(d => d.frame === self), way + ': no download from the guide while it is made');
      cmdTabs.push({ way, id: o.tab.targetId });
      console.log('  ' + way + ': a new tab, ' + JSON.stringify(p));
    }
    if (mac) {          // (on a Mac, Ctrl-click is the right-click: its menu holds 'Open link in new tab', the way above; nothing opens and the guide stays)
      const o = await openWay({ modifiers: CTRL });
      assert.ok(o.menu === 1 && !o.tab && o.stayed && saved.length === o.d0, 'Ctrl-click on a Mac: the right-click menu, nothing opened: ' + JSON.stringify({ menu: o.menu, tab: !!o.tab, stayed: o.stayed }));
    }
    await until(`document.getElementById('as-pdf').getAttribute('aria-busy')==='true'`, 'the guide\'s link still shows its progress', 8000);
  }],
  ['PDF3 the link opened by itself (a new tab) waits on a small page with the progress, in the dashboard\'s look, then downloads', async () => {
    if (!cold) { console.log('  (not seen: every variant of r' + revision + ' is ready)'); return; }
    await tab.goto(base + '/projects', 'document.readyState==="complete"');
    await tab.js(`localStorage.removeItem('folding-board-theme')`);
    await tab.send('Page.navigate', { url: base + url });
    await tab.until(`document.querySelector('main h1') && document.querySelector('.bar[role=progressbar]')`, 'the waiting page', 20000);
    await sleep(2500);
    const look = () => tab.js(`(()=>{const h=document.querySelector('h1'),b=document.body,st=document.getElementById('state'),bar=document.querySelector('.bar'),cs=e=>getComputedStyle(e);
      return {title:document.title,h1:h1Text(),h1Font:cs(h).fontFamily,h1Weight:cs(h).fontWeight,h1Case:cs(h).textTransform,bodyFont:cs(b).fontFamily,bodyWeight:cs(b).fontWeight,
        bg:cs(b).backgroundColor,ink:cs(b).color,state:st.textContent,now:bar.getAttribute('aria-valuenow'),radius:cs(bar).borderTopLeftRadius};function h1Text(){return h.textContent.trim();}})()`);
    const light = await look();
    assert.match(light.title, new RegExp('Assembly PDF r' + revision), 'its title');
    assert.ok(/Gabarito/.test(light.h1Font) && +light.h1Weight >= 700 && light.h1Case === 'uppercase', 'the title in Gabarito, bold, uppercase: ' + JSON.stringify(light));
    assert.ok(/JetBrains Mono/.test(light.bodyFont) && +light.bodyWeight === 300, 'the body in JetBrains Mono 300');
    assert.equal(light.bg, 'rgb(255, 255, 255)', 'white by default');
    assert.ok(parseFloat(light.radius) <= 2, 'sharp corners');
    assert.match(light.state, /^(Preparing PDF… \d+ %|PDF queued)/, 'its progress: ' + light.state);
    await tab.shot('pdf_waiting_page_light');
    await tab.js(`localStorage.setItem('folding-board-theme','dark')`);
    await tab.send('Page.reload', {}); await tab.until(`document.querySelector('main h1')`, 'the waiting page again', 20000); await sleep(1500);
    const dark = await look();
    await tab.shot('pdf_waiting_page_dark');
    assert.notEqual(dark.bg, 'rgb(255, 255, 255)', 'dark with the dashboard\'s dark theme: ' + dark.bg);
    assert.match(dark.state, /^(Preparing PDF… \d+ %|PDF queued|Ready)/, 'its progress in dark: ' + dark.state);
    await tab.js(`localStorage.removeItem('folding-board-theme')`);
    // both wait for the same build: the guide's link and this tab download when it is ready
    const t0 = Date.now();
    for (let t = 0; t < BUILD_LIMIT / 1000 && (await status(revision, variant)).state !== 'ready'; t += 2) await sleep(2000);
    assert.equal((await status(revision, variant)).state, 'ready', 'the PDF is made');
    for (let t = 0; t < 40 && (!page.began.length || !tab.began.length); t++) await sleep(500);
    await sleep(1500);
    console.log('  ready ' + Math.round((Date.now() - t0) / 1000) + ' s after the waiting page; downloads: page ' + JSON.stringify(page.began) + ' tab ' + JSON.stringify(tab.began));
    assert.ok(page.began.some(d => d.url.includes(url)), 'the guide\'s download started by itself');
    assert.ok(tab.began.some(d => d.url.includes(url)), 'the tab\'s download started by itself');
    assert.match(page.began[0].name, /\.pdf$/, 'a PDF file: ' + page.began[0].name);
    const l = await link();
    assert.equal(l.text, 'Download assembly PDF', 'the link reads as before');
    assert.notEqual(l.busy, 'true', 'not busy');
    assert.equal(l.note, '', 'no error under it');
  }],
  ['PDF6b each tab opened while it was made (Cmd-click, a middle click, \'Open link in new tab\') downloads the PDF by itself when it is ready', async () => {
    if (!cold) { console.log('  (not seen: every variant of r' + revision + ' is ready)'); return; }
    assert.ok(cmdTabs.length === WAYS.length, 'the tabs of PDF6: ' + cmdTabs.length);
    for (let t = 0; t < 60 && cmdTabs.some(c => !saved.some(d => d.frame === c.id)); t++) await sleep(500);
    for (const c of cmdTabs) {
      const d = saved.find(x => x.frame === c.id);
      assert.ok(d && d.url.includes(url) && /\.pdf$/.test(d.name), c.way + ': its tab downloaded the PDF: ' + JSON.stringify(d || saved.map(x => x.name)));
    }
    console.log('  the tabs\' downloads: ' + JSON.stringify(cmdTabs.map(c => [c.way, saved.find(x => x.frame === c.id).name])));
  }],
  ['PDF4 a ready PDF is served at once and a click downloads it at once, natively', async () => {
    if (!loaded) await page.goto(`${base}/p/folding-board/history/guide?rev=${revision}#ws=assembly&kit=${kit}&rear=${rear}&chapter=1&step=0&theme=light`, READY);
    for (let t = 0; t < BUILD_LIMIT / 1000 && (await status(revision, variant)).state !== 'ready'; t += 2) await sleep(2000);
    assert.equal((await status(revision, variant)).state, 'ready', variant + ' is ready');
    const t0 = Date.now(), r = await fetch(base + url), bytes = Buffer.from(await r.arrayBuffer()), ms = Date.now() - t0;
    assert.equal(r.status, 200, 'served');
    assert.ok(ms < 2500, 'at once: ' + ms + ' ms');
    assert.equal(bytes.subarray(0, 5).toString(), '%PDF-', 'a PDF');
    assert.ok(bytes.subarray(-1024).toString('latin1').includes('%%EOF'), 'a whole PDF (' + bytes.length + ' bytes)');
    assert.match(r.headers.get('content-disposition') || '', /attachment; filename=".+\.pdf"/, 'as a download: ' + r.headers.get('content-disposition'));
    await sleep(1500);
    page.began.length = 0;
    const texts = [];
    const watcher = setInterval(() => link().then(l => texts.push(l.text)).catch(() => {}), 150);
    await press();
    for (let t = 0; t < 20 && !page.began.length; t++) await sleep(200);
    clearInterval(watcher);
    assert.ok(page.began.some(d => d.url.includes(url)), 'the download began at once: ' + JSON.stringify(page.began));
    assert.ok(page.began[0].t, 'its time');
    assert.ok(!texts.some(t => /Preparing|queued/.test(t)), 'no "Preparing" for a ready PDF: ' + JSON.stringify([...new Set(texts)]));
  }],
  ['PDF7 a ready PDF: Cmd-click (Ctrl-click off a Mac) and a middle click download it at once from the guide; \'Open link in new tab\' downloads it at once in that tab', async () => {
    await until(`document.getElementById('as-pdf').hasAttribute('download')`, 'the ready link with its download attribute', 10000);
    const l = await link();
    assert.ok(l.download && /\.pdf$/.test(l.download) && l.target === null, 'ready: the link downloads (its name, no new tab): ' + JSON.stringify(l));
    for (const [way, how] of WAYS) {
      const o = await openWay(how);
      for (let t = 0; t < 25 && saved.length === o.d0; t++) await sleep(100);
      const d = saved.slice(o.d0)[0], from = how ? self : o.tab && o.tab.targetId;
      assert.ok(d && d.frame === from && d.url.includes(url) && d.t - o.t0 < 2500, way + ': the download at once, from ' + (how ? 'the guide' : 'its tab') + ': ' + JSON.stringify(d && { ...d, ms: d.t - o.t0, guide: d.frame === self }));
      assert.equal(d.name, l.download, way + ': under the link\'s name');
      if (how) assert.ok(!o.tab, way + ': no tab for a ready PDF');
      else { const p = await o.S.read(/^Assembly PDF/, 8).catch(() => null); assert.ok(!p || !/^Assembly PDF/.test(p.title), way + ': no waiting page for a ready PDF: ' + JSON.stringify(p)); }
      assert.ok(o.stayed, way + ': the guide stays');
      console.log('  ' + way + ': ' + d.name + ' in ' + (d.t - o.t0) + ' ms');
    }
  }],
  ['PDF5 a project\'s own PDF link opened by itself (a new tab) waits on the same page while it is made, then downloads under the link\'s name', async () => {
    const pid = FIXTURES.tray;
    await tab.goto(`${base}/p/${pid}/#ws=assembly&theme=light`, `window.BoardViewer && BoardViewer.ready && document.getElementById('as-pdf') && document.getElementById('as-pdf').getAttribute('href')`);
    await sleep(1500);
    const l = await tab.js(`(()=>{const a=document.getElementById('as-pdf');return {href:a.getAttribute('href'),download:a.getAttribute('download')};})()`);
    assert.ok(l.href && /\/history\/manual\.pdf\?rev=\d+&name=/.test(l.href) && /\.pdf$/.test(l.download || ''), 'the project\'s link carries its name: ' + JSON.stringify(l));
    tab.began.length = 0;
    await tab.send('Page.navigate', { url: new URL(l.href, base).href });
    let shown = null;
    for (let t = 0; t < BUILD_LIMIT / 500 && !tab.began.length; t++) {
      if (!shown) shown = await tab.js(`(()=>{const h=document.querySelector('main h1');if(!h||!document.querySelector('.bar[role=progressbar]'))return null;const cs=getComputedStyle(h);
        return {title:document.title,font:cs.fontFamily,caps:cs.textTransform,body:getComputedStyle(document.body).fontFamily,state:document.getElementById('state').textContent};})()`).catch(() => null);
      await sleep(500);
    }
    assert.ok(tab.began.length, 'the download started by itself');
    assert.equal(tab.began[0].name, l.download, 'saved under the link\'s own name');
    if (shown) {
      assert.match(shown.title, /^Assembly PDF r\d+/, 'the waiting page: ' + JSON.stringify(shown));
      assert.ok(/Gabarito/.test(shown.font) && shown.caps === 'uppercase' && /JetBrains Mono/.test(shown.body), 'in the dashboard\'s look: ' + JSON.stringify(shown));
      assert.match(shown.state, /^(Preparing PDF…|PDF queued|Ready)/, 'its progress: ' + shown.state);
      console.log('  the waiting page: ' + JSON.stringify(shown));
    } else console.log('  (the waiting page not seen: this project\'s PDF was ready)');
  }]
];
const failed = await runTests(page, tests);
await page.close(); await tab.close();
console.log(failed ? 'FAILED: ' + failed : 'ALL ASSEMBLY PDF CHECKS PASSED');
process.exit(failed ? 1 : 0);
