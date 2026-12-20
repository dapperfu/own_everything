// check_ux_questions_popup.mjs (16 Dec 2026) — what the agent asks comes up at once in a pop-up, one question a page, by the dialog standard; closing
// it answers nothing and the questions wait in NEEDS YOU. On a scratch dashboard (never :8765) with a throwaway project this check makes (archived, then
// deleted at the end); its questions are asked in the SCRATCH copy's database the way the agent's questions tool asks them (project_questions.ask; a
// measurement card outside a batch: projects.ask, as the console and the command line ask). Real pointer clicks and keys:
//   Q1  a question already waiting when the page opens stays in NEEDS YOU: no pop-up
//   Q2  questions asked while the page is open come up by themselves, the new ones first: a dialog of the standard, QUESTION 1 OF 4
//   Q3  the measurement's photo whole with its span drawn on it; Next with nothing says to answer first; 42 and Enter answer it: 2 OF 4, one fewer
//   Q4  Other on a choice: the options dim, Next answers it in the person's words (one line in NEEDS YOU)
//   Q5  a text question has no Other; Skip with the project stopped: SKIPPED in the register, the stop released, its batch sent, one follow-up
//   Q6  the last page reads Done: Yes, Done: answered, the pop-up closes itself, the focus back where it was
//   Q7  closing answers nothing, the focus goes back; the last call: it comes back once by itself 5 minutes before its deadline; closed again, it stays
//   Q8  a reload opens nothing by itself; the batch's label in NEEDS YOU opens it at its question; Esc closes, the focus back on the label
//   Q9  behind another pop-up it waits until that one closes; Skip on a measurement takes it out of NEEDS YOU with no 'Provide measurement' row,
//       also once the agent records a value for it
//   Q10 typing elsewhere: it waits until 4 s after the last key; answered elsewhere while shown, the page stays and Next moves on
//   Q11 a pointer held on the 3D view keeps it waiting; a measurement card asked outside a batch: typed and closed asks first ("Close without
//       saving?"); it comes back once by itself after the delay (shortened here); a page answered elsewhere goes; closed again, it stays
//   Q12 Skip in a batch that still waits: the skipped question is one line in its batch (SKIPPED, no answer form), one fewer waits, and the
//       register holds the value in use, answerable
//   Q13 (17 Dec) past their deadline, closed questions no longer wait (NEEDS YOU's count drops) but stay queued: they come back behind the next
//       new question with the value in use ('In use: no', 'In use: nothing yet') above their answer; Skip keeps the value and is recorded (it never
//       comes back), Next answers late, Other gives words; the register keeps its ANSWER
//   Q14 (17 Dec) the return after a close survives a reload and a visit to another project: it comes back once when due, never again after
//   Q15 (17 Dec) words for where the person is (Other on the location question): only the country and region are kept; the agent reads the
//       words once, in its news, and then nothing holds them
//   Q16 the dark theme; a 390x844 phone: full screen, the photo fits, 44 px targets, no sideways scroll
//   Q17 the board: a measurement card from its console comes up the same way (the card is removed again at the end)
// Pictures (UI_SCREENSHOTS): NEEDS YOU with the batch's label, light 1440, the Other page, the value in use, dark 1440, the dark phone.
//   node v10/study/check_ux_questions_popup.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync, realpathSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { args, launch, runTests, sleep } from './ux_cdp.mjs';

const { base, board } = args('check_ux_questions_popup.mjs');
const HERE = dirname(fileURLToPath(import.meta.url)), WORK = join(HERE, '..', 'work');
const page = await launch({ width: 1440, height: 900 });
const js = e => page.js(e), until = (e, what, ms = 30000) => page.until(e, what, ms);
const PY = existsSync('/usr/bin/python3') ? '/usr/bin/python3' : 'python3';
const LIB = `document.getElementById('library') && !document.getElementById('library').hidden && document.querySelector('#cards table')`;
const READY = `window.BoardWork && window.BoardQuestions && document.getElementById('cht') && document.getElementById('chl').checkVisibility() && BoardQuestions.state()`;
const POP = `document.querySelector('dialog.q-pop[open]')`;
const shots = [];
async function shot(name) { const f = await page.shot(name); if (f) { shots.push(f); console.log('  picture: ' + f); } }
async function press(expr, what) {                                    // a real click at the centre of the element the expression finds
  await js(`(()=>{const e=${expr};if(e)e.scrollIntoView({block:'nearest',inline:'nearest'});})()`); await sleep(150);
  const at = await js(`(()=>{const e=${expr};if(!e)return null;const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await page.click(at[0], at[1]);
}
const answers = () => page.requests.filter(r => r.method === 'POST' && /\/answer$/.test(r.url)).length;
const libToken = () => js(`fetch('/projects').then(r=>r.text()).then(t=>t.match(/name="project-token" content="([^"]+)"/)[1])`);
// the pop-up as the person sees it: its title (as drawn: capitals), the question, the button labels, Other
const shown = () => js(`(()=>{const d=${POP};if(!d)return null;const t=d.querySelector('.bd-title'),h=d.querySelector('.q-page h3'),o=d.querySelector('.q-other'),n=d.querySelector('.q-next'),s=d.querySelector('.q-skip');
  return {title:t.innerText,q:h?h.textContent:'',next:n.textContent,skip:s?s.textContent:'',other:!!o,words:o?o.value:'',err:d.querySelector('.q-perr').textContent};})()`);
const count = () => js(`(document.querySelector('#approvals .apv-n')||{}).textContent||'0'`);
const serverState = () => js(`fetch('/p/${PID}/questions',{cache:'no-store'}).then(r=>r.json()).then(d=>d.state)`);

// the scratch dashboard's own data folder: the one whose projects hold the project this check just made (never the live data)
const MAIN_DATA = (() => { try { return realpathSync(join(execFileSync('git', ['-C', HERE, 'worktree', 'list', '--porcelain'], { encoding: 'utf8' }).split('\n')[0].slice(9), 'v10', 'work', 'data')); } catch { return ''; } })();
let DATA = '', PID = '';
function py(code, ...rest) {
  return execFileSync(PY, ['-c', 'import sys,json; sys.path.insert(0, sys.argv[1]); import projects as P, project_questions as Q\n' + code, WORK, ...rest],
    { env: { ...process.env, BOARD_WORK_DATA: DATA, BOARD_WORK_EVENTS: join(DATA, '..', 'events.jsonl'), BOARD_GENERATOR_PYTHON: '/usr/bin/false', BOARD_QUESTIONS_TIMER: 'off' }, encoding: 'utf8' }).trim().split('\n').pop();
}
function scratchData(pid) {
  const port = new URL(base).port, tmp = process.env.TMPDIR || '/tmp';
  const places = [process.env.BOARD_WORK_DATA, process.env.BOARD_UI_SCRATCH && join(process.env.BOARD_UI_SCRATCH, 'serve_' + port, 'data'), join(tmp, 'board-ui', 'serve_' + port, 'data')].filter(Boolean);
  for (const d of places) {
    try {
      if (!existsSync(join(d, 'projects', 'index.sqlite')) || (MAIN_DATA && realpathSync(d) === MAIN_DATA)) continue;
      DATA = d;
      if (py('import sqlite3; print(bool(sqlite3.connect(str(P.ROOT/"index.sqlite")).execute("SELECT 1 FROM project WHERE id=?",(sys.argv[2],)).fetchone()))', pid) === 'True') return d;
    } catch { /* not this one */ }
    DATA = '';
  }
  throw Error('the scratch dashboard\'s data folder was not found (start it with ui_serve.sh; looked in ' + places.join(', ') + ')');
}
// the project's brief, a photo (a 4:3 picture made here), its delivery place (so no location card joins the batches: this check is about the pop-up)
function setup(pid) {
  return JSON.parse(py(`import struct, zlib, manufacturers
pid=sys.argv[2]
def png(w, h):
    a = bytes([0]) + b''.join(bytes((150, 160, 170) if (x // 75) % 2 else (205, 208, 212)) for x in range(w))
    b = bytes([0]) + b''.join(bytes((205, 208, 212) if (x // 75) % 2 else (150, 160, 170)) for x in range(w))
    raw = b''.join(a if (y // 75) % 2 else b for y in range(h))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\\x89PNG\\r\\n\\x1a\\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b'')
with P.database() as db:
    P.entry(db, pid, P.uid(), 'note', 'A clip that holds a lamp on my bike handlebar.')
    photo = P.uid(); data = png(1200, 900); (P.ROOT / 'media' / photo).write_bytes(data)
    P.entry(db, pid, photo, 'media', 'handlebar.png', 'image/png', len(data))
    version, _ = manufacturers.location(db, pid)
    manufacturers.save_destination(db, pid, dict(version=version, country='ES', subdivision=''))
print(json.dumps(dict(photo=photo)))`, pid));
}
// the agent asks: one batch for one turn (its message, already answered by the agent), as the questions tool does
let turns = 0;
function ask(items, deadline = 30) {
  turns++;
  return JSON.parse(py(`import project_queue
pid, n = sys.argv[2], sys.argv[3]
with P.database() as db:
    mid, _ = project_queue.enqueue(db, pid, 'Design the clip, step ' + n + '.', 'popup-check-%s-%s' % (n, pid))
    db.execute("UPDATE project_message SET state='done',reply='Asked the owner.' WHERE id=?", (mid,))
    out = Q.ask(db, pid, mid, json.loads(sys.argv[4]), int(sys.argv[5]), 'what only the owner knows')
print(json.dumps(out))`, PID, String(turns), JSON.stringify(items), String(deadline)));
}
const deadline = (batch, seconds) => py(`with P.database() as db: db.execute('UPDATE ask_batch SET deadline=? WHERE id=?', (Q.now() + float(sys.argv[4]), sys.argv[3]))
Q.touch(sys.argv[2])`, PID, batch, String(seconds));
const followups = () => Number(py(`with P.database() as db: print(db.execute("SELECT count(*) FROM project_message WHERE project=? AND nonce LIKE 'followup-%'", (sys.argv[2],)).fetchone()[0])`, PID));
const held = () => py('import project_queue; print(project_queue.held(sys.argv[2]))', PID) === 'True';
const item = (s, id) => [...s.batches.flatMap(b => b.items), ...s.legacy, ...s.assumptions].find(x => x.id === id);
// (17 Dec) what still waits is answered on another device (yes/no questions and measurement cards): a step starts with nothing waiting
const answerRest = () => Number(py(`with P.database() as db:
    s = Q.listing(db, sys.argv[2])
    for b in s['batches']:
        for x in b['items']:
            if b['state'] == 'open' and x['state'] == 'open' and x['kind'] == 'yesno':
                Q.answer(db, sys.argv[2], dict(id=x['id'], revision=x['revision'], answer=dict(yes=False)))
    for x in s['legacy']:
        P.answer(db, sys.argv[2], dict(id=x['id'], revision=x['revision'], value=3, unit='mm'))
    print(Q.listing(db, sys.argv[2])['counts']['waiting'])
Q.touch(sys.argv[2])`, PID));
const later = () => js(`JSON.parse(localStorage.getItem('questions-later:${PID}'))`);
// the line over the answer of the page shown, and whether it is above the answer control
const inUse = () => js(`(()=>{const d=${POP},l=d&&d.querySelector('.q-page .q-fb'),f=d&&d.querySelector('.q-page form');if(!l)return null;
  return {text:l.textContent.trim(),above:!!f&&!!(l.compareDocumentPosition(f)&Node.DOCUMENT_POSITION_FOLLOWING)&&l.getBoundingClientRect().bottom<=f.getBoundingClientRect().top+1};})()`);

let photo = '', A = '', B = '', C = '', D = '', E = '', F = '', G = '', b2 = '', b3 = '', BOARDQ = '';
await page.goto(base + '/projects', LIB);
{
  const token = await libToken();
  PID = await js(`fetch('/projects',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({name:'Questions check '+Date.now().toString(36),provider:'claude'})}).then(r=>r.json()).then(j=>j.id)`);
  scratchData(PID); console.log('  the scratch dashboard\'s data: ' + DATA + ' · project ' + PID);
  photo = setup(PID).photo;
  A = ask([{ kind: 'yesno', title: 'Will the lamp be used in the rain?', instructions: 'Rain needs a sealed clip.' }]).items[0].id;
}
const page$ = base + '/p/' + PID + '/#ws=design';
const failed = await runTests(page, [
  ['Q1 a question already waiting when the page opens stays in NEEDS YOU: no pop-up', async () => {
    await page.goto(page$, READY);
    await until(`BoardQuestions.state().counts.waiting===1`, 'the waiting question in the page\'s state', 20000);
    await sleep(6000);          // (more than one 5 s read of the state)
    assert.equal(await js(`!!${POP}`), false, 'no pop-up for what waited before the page opened');
    assert.deepEqual(await js(`JSON.parse(localStorage.getItem('questions-seen:${PID}'))`), [A], 'what waits is kept as seen');
    assert.equal(await count(), '1', 'it waits in NEEDS YOU');
  }],
  ['Q2 questions asked while the page is open come up by themselves, the new ones first: a dialog of the standard, QUESTION 1 OF 4', async () => {
    await press(`document.getElementById('cht')`, 'the message box');          // (the focus is there: it comes back there)
    const r = ask([
      { kind: 'number', title: 'Bar diameter at the clip', instructions: 'Measure across the bar where the clip goes.', guide: 'diameter', unit: 'mm', photo, points: [0.25, 0.5, 0.75, 0.5] },
      { kind: 'choice', title: 'How should it hold the lamp?', instructions: 'Pick one.', options: ['A strap', 'A screw clamp', 'A snap ring'], assume: { value: 'A screw clamp', basis: 'The common way to hold a lamp' } },
      { kind: 'text', title: 'Which lamp is it?', instructions: 'Its maker and model.' }]);
    [B, C, D] = r.items.map(x => x.id); b2 = r.batch;
    await until(POP, 'the pop-up opens by itself within one read of the state', 15000);
    const d = await js(`(()=>{const d=${POP},b=(getComputedStyle(d,'::backdrop').backgroundColor.match(/[\\d.]+/g)||[]).map(Number),save=d.querySelector('form > button.btn.primary');
      return {std:d.classList.contains('bd-dialog'),modal:d.matches(':modal'),x:!!d.querySelector('[data-dialog-close]'),alpha:b.length>3?b[3]:1,save:save?getComputedStyle(save).display:'',
        focus:document.activeElement&&document.activeElement.matches('dialog.q-pop form input[type=number]'),skipLeft:d.querySelector('.q-skip').getBoundingClientRect().right<=d.querySelector('.q-next').getBoundingClientRect().left,
        place:d.querySelector('.q-other').placeholder};})()`);
    assert.deepEqual([d.std, d.modal, d.x], [true, true, true], 'a modal dialog of the standard with its X: ' + JSON.stringify(d));
    assert.ok(d.alpha >= 0.18 && d.alpha <= 0.45, 'the page behind dimmed a little: ' + d.alpha);
    const s = await shown();
    assert.deepEqual([s.title, s.q, s.next, s.skip, s.other], ['QUESTION 1 OF 4', 'Bar diameter at the clip', 'Next', 'Skip', true], 'the new questions first: ' + JSON.stringify(s));
    assert.equal(d.save, 'none', 'the card\'s own Save is hidden: Next sends');
    assert.ok(d.skipLeft, 'Skip at the left, Next at the right');
    assert.equal(d.place, 'Other: your own answer');
    assert.ok(d.focus, 'the focus on the answer');
    await shot('questions-popup-1-light-1440');
  }],
  ['Q3 the photo whole with its span drawn on it; Next with nothing says to answer first; 42 and Enter answer it: 2 OF 4, one fewer in NEEDS YOU', async () => {
    await until(`(i=>i&&i.complete&&i.naturalWidth>0)(${POP}.querySelector('figure.photo-guide img'))`, 'the photo', 15000);
    const f = await js(`(()=>{const d=${POP},i=d.querySelector('figure.photo-guide img'),v=d.querySelector('figure.photo-guide svg'),a=i.getBoundingClientRect(),b=v.getBoundingClientRect(),r=d.getBoundingClientRect();
      return {img:[a.left,a.top,a.width,a.height],svg:[b.left,b.top,b.width,b.height],dlg:[r.left,r.top,r.right,r.bottom],ratio:a.width/a.height,marks:v.querySelectorAll('polyline').length,dots:v.querySelectorAll('circle').length};})()`);
    f.img.forEach((v, k) => assert.ok(Math.abs(v - f.svg[k]) <= 1, 'the marks drawn over the photo itself: ' + JSON.stringify(f)));
    assert.ok(Math.abs(f.ratio - 4 / 3) < 0.02, 'the photo whole, not cropped or stretched: ' + f.ratio);
    assert.ok(f.img[0] >= f.dlg[0] && f.img[0] + f.img[2] <= f.dlg[2] && f.img[1] >= f.dlg[1] && f.img[1] + f.img[3] <= f.dlg[3], 'inside the pop-up: ' + JSON.stringify(f));
    assert.ok(f.marks >= 1 && f.dots === 2, 'the span and its two ends: ' + JSON.stringify(f));
    assert.equal(await count(), '4');
    const sent = answers();
    await press(`${POP}.querySelector('.q-next')`, 'Next'); await sleep(400);
    assert.equal((await shown()).err, 'Answer first.', 'Next with nothing says so');
    assert.equal(answers(), sent, 'nothing sent');
    await press(`${POP}.querySelector('form input[type=number]')`, 'the number'); await page.type('42'); await page.key('Enter');
    await until(`${POP} && ${POP}.querySelector('.bd-title').innerText==='QUESTION 2 OF 4'`, 'the next page', 10000);
    assert.equal(answers() - sent, 1, 'one answer sent');
    assert.equal(item(await serverState(), B).value, 42, 'the measurement is 42 mm');
    await until(`(document.querySelector('#approvals .apv-n')||{}).textContent==='3'`, 'one fewer in NEEDS YOU', 10000);
  }],
  ['Q4 Other on a choice: the options dim, and Next answers it in the person\'s own words', async () => {
    const words = 'The clamp of my old lamp';
    assert.equal((await shown()).q, 'How should it hold the lamp?');
    assert.equal(await js(`${POP}.querySelectorAll('.q-opts input[type=radio]').length`), 3, 'its options');
    await press(`${POP}.querySelector('.q-other')`, 'Other'); await page.type(words);
    const dim = await js(`(f=>({off:f.classList.contains('q-off'),o:+getComputedStyle(f).opacity}))(${POP}.querySelector('.q-page form'))`);
    assert.ok(dim.off && dim.o < 0.7, 'the options dim while Other holds words: ' + JSON.stringify(dim));
    await shot('questions-popup-2-other-1440');
    await press(`${POP}.querySelector('.q-next')`, 'Next');
    await until(`${POP} && ${POP}.querySelector('.bd-title').innerText==='QUESTION 3 OF 4'`, 'the next page', 10000);
    const c = item(await serverState(), C);
    assert.deepEqual([c.state, c.answer && c.answer.other], ['answered', words], 'answered in words: ' + JSON.stringify(c));
    await until(`[...document.querySelectorAll('#needs-questions .q-done')].some(p=>p.textContent.includes(${JSON.stringify(words)}))`, 'the words in NEEDS YOU', 10000);
    const line = await js(`(b=>{const s=getComputedStyle(b);return [s.whiteSpace,s.textOverflow]})([...document.querySelectorAll('#needs-questions .q-done b')].find(b=>b.textContent===${JSON.stringify(words)}))`);
    assert.deepEqual(line, ['nowrap', 'ellipsis'], 'one line in NEEDS YOU');
  }],
  ['Q5 a text question has no Other; Skip with the project stopped: SKIPPED in the register, the stop released, its batch sent once, one follow-up', async () => {
    const s = await shown();
    assert.deepEqual([s.q, s.other, s.next], ['Which lamp is it?', false, 'Next'], 'a text question, its words are the answer: ' + JSON.stringify(s));
    assert.ok(await js(`!!${POP}.querySelector('textarea')`));
    py(`import project_queue, common as W
path = project_queue.hold_path(sys.argv[2]); path.parent.mkdir(parents=True, exist_ok=True); W._write_json(str(path), dict(t=1))`, PID);
    assert.ok(held(), 'the project is stopped (STOP\'s hold)');
    const before = followups();
    await press(`${POP}.querySelector('.q-skip')`, 'Skip');
    await until(`${POP} && ${POP}.querySelector('.bd-title').innerText==='QUESTION 4 OF 4'`, 'the next page', 10000);
    const st = await serverState(), d = item(st, D), b = st.batches.find(x => x.id === b2);
    assert.deepEqual([d.state, d.assumed && d.assumed.skipped, d.assumed && d.assumed.by], ['assumed', true, 'owner'], 'skipped by the owner: ' + JSON.stringify(d));
    assert.equal(held(), false, 'Skip is the owner\'s answer: the agent works again');
    assert.equal(b.state, 'sent', 'nothing left open: the batch goes to the agent');
    assert.equal(followups() - before, 1, 'one follow-up turn');
    await until(`[...document.querySelectorAll('#needs-questions .q-reg .q-arow')].some(p=>p.textContent.includes('Which lamp is it?') && p.querySelector('b').textContent==='SKIPPED')`, 'SKIPPED in the register', 10000);
  }],
  ['Q6 the last page reads Done: Yes and Done answer it, the pop-up closes itself, the focus back in the message box', async () => {
    const s = await shown();
    assert.deepEqual([s.q, s.next], ['Will the lamp be used in the rain?', 'Done'], 'the question that waited before, last: ' + JSON.stringify(s));
    await press(`${POP}.querySelector('.q-next')`, 'Done'); await sleep(400);
    assert.equal((await shown()).err, 'Answer first.', 'yes or no first');
    await press(`${POP}.querySelector('.q-yn button')`, 'Yes');
    await press(`${POP}.querySelector('.q-next')`, 'Done');
    await until(`!${POP}`, 'it closes itself after the last page', 10000);
    assert.equal(item(await serverState(), A).answer.yes, true, 'answered yes');
    await until(`document.activeElement && document.activeElement.id==='cht'`, 'the focus back in the message box', 3000);
    await until(`!document.querySelector('#approvals .apv-n')`, 'nothing waits', 10000);
  }],
  ['Q7 closing answers nothing and the focus goes back; the last call: it comes back once by itself 5 minutes before its deadline; closed again, it stays', async () => {
    const r = ask([{ kind: 'yesno', title: 'Is the bar carbon?', instructions: 'Carbon needs a wider clamp.', assume: { value: false, basis: 'Most bars are aluminium' } }]);
    E = r.items[0].id; b3 = r.batch;
    await until(POP, 'the pop-up', 15000);
    assert.equal((await shown()).title, 'QUESTION', 'one question: no count');
    const sent = answers();
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed', 5000);
    assert.equal(answers(), sent, 'closing sends nothing');
    assert.equal(item(await serverState(), E).state, 'open', 'it still waits');
    await until(`document.activeElement && document.activeElement.id==='cht'`, 'the focus back in the message box', 3000);
    deadline(b3, 270);          // (closed with half an hour left: 5 minutes before the deadline is the last call)
    await until(POP, 'the last call: it comes back by itself', 15000);
    assert.deepEqual([(await shown()).title, (await shown()).q], ['QUESTION', 'Is the bar carbon?']);
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed again', 5000);
    deadline(b3, 250);
    await sleep(12000);
    assert.equal(await js(`!!${POP}`), false, 'closed twice: it waits in NEEDS YOU');
    deadline(b3, 3600);
  }],
  ['Q8 a reload opens nothing by itself; the batch\'s label in NEEDS YOU opens it at its question; Esc closes, the focus back on the label', async () => {
    await page.reload(READY);
    await sleep(8000);
    assert.equal(await js(`!!${POP}`), false, 'no pop-up after a reload');
    assert.equal(await count(), '1', 'it waits in NEEDS YOU');
    await press(`document.querySelector('#sneeds [data-need=need]')`, 'the needs-you icon');
    await until(`document.getElementById('approvals').getBoundingClientRect().height>0`, 'NEEDS YOU', 5000);
    const label = `document.querySelector('#needs-questions .q-batch[data-batch="${b3}"] .q-open')`;
    assert.equal(await js(`${label}.textContent`), '1 QUESTION');
    await shot('questions-popup-0-needs-you-1440');
    await press(label, 'the batch\'s label');
    await until(POP, 'the pop-up from the label', 5000);
    assert.deepEqual([(await shown()).title, (await shown()).q], ['QUESTION', 'Is the bar carbon?']);
    await page.key('Escape');
    await until(`!${POP}`, 'Esc closes it', 5000);
    await until(`document.activeElement && document.activeElement.classList.contains('q-open')`, 'the focus back on the label', 3000);
  }],
  ['Q9 behind another pop-up it waits until that one closes; Skip on a measurement takes it out of NEEDS YOU with no \'Provide measurement\' row, also once the agent records a value', async () => {
    await press(`document.getElementById('psetb')`, 'the gear');
    await until(`document.querySelector('dialog.setp[open]')`, 'Settings', 10000);
    F = ask([{ kind: 'number', title: 'Width of the lamp mount', instructions: 'Across the mount, where the clip holds it.', guide: 'width', unit: 'mm' }]).items[0].id;
    await sleep(7000);
    assert.equal(await js(`!!${POP}`), false, 'nothing over Settings');
    await press(`document.querySelector('dialog.setp[open] [data-dialog-close]')`, 'Settings\' X');
    await until(POP, 'the pop-up once Settings closed', 6000);
    const s = await shown();
    assert.deepEqual([s.title, s.q], ['QUESTION 1 OF 2', 'Width of the lamp mount'], 'the new one first, then the one that waited: ' + JSON.stringify(s));
    await until(`(document.querySelector('#approvals .apv-n')||{}).textContent==='2'`, 'two wait', 10000);
    await press(`${POP}.querySelector('.q-skip')`, 'Skip');
    await until(`${POP} && ${POP}.querySelector('.bd-title').innerText==='QUESTION 2 OF 2'`, 'the next page', 10000);
    const f = item(await serverState(), F);
    assert.deepEqual([f.state, f.assumed && f.assumed.skipped, f.value], ['assumed', true, null], 'skipped, no value: ' + JSON.stringify(f));
    await until(`(document.querySelector('#approvals .apv-n')||{}).textContent==='1'`, 'one fewer in NEEDS YOU', 10000);
    // (the engineering issues are read again after an answer: the measurement still has no value, so its 'Provide measurement' row is in the list)
    const ROW = `document.querySelector('#activity-needs > details[data-task="measurement-${F}"]')`;
    await until(ROW, 'its row read again', 15000); await sleep(500);
    assert.equal(await js(`${ROW}.hidden || !${ROW}.getClientRects().length`), true, 'no \'Provide measurement\' row in NEEDS YOU for what the owner skipped');
    assert.ok(await js(`[...document.querySelectorAll('#needs-questions .q-reg .q-arow')].some(p=>p.textContent.includes('Width of the lamp mount') && p.querySelector('b').textContent==='SKIPPED')`), 'SKIPPED in the register');
    // (the agent then records a value for it: the owner's Skip still stands, so NEEDS YOU does not ask it again; the register shows the value)
    py(`with P.database() as db: Q.assume(db, sys.argv[2], None, [dict(id=sys.argv[3], value=31, unit='mm', basis='A common mount width')])`, PID, F);
    await until(`[...document.querySelectorAll('#needs-questions .q-reg .q-arow')].some(p=>p.textContent.includes('Width of the lamp mount') && /31/.test(p.querySelector('b').textContent))`, 'the agent\'s value in the register', 15000);
    await sleep(600);          // (the issues are drawn in the same read of the state, right after the questions)
    assert.equal(await js(`${ROW}.hidden`), true, 'still no \'Provide measurement\' row in NEEDS YOU once the agent records a value');
    assert.equal(await count(), '1', 'still one waits in NEEDS YOU');
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed', 5000);
  }],
  ['Q10 typing elsewhere: it waits until 4 s after the last key; answered elsewhere while shown, the page stays and Next moves on', async () => {
    await press(`document.getElementById('cht')`, 'the message box');
    G = ask([{ kind: 'yesno', title: 'Should the clip fold flat?', instructions: 'Flat for a bag.' }]).items[0].id;
    let t0 = 0;          // (8 keys a second apart: the state with the question comes while the person types)
    for (let k = 0; k < 8; k++) { await page.key('a'); t0 = Date.now(); assert.equal(await js(`!!${POP}`), false, 'nothing while typing'); if (k < 7) await sleep(750); }
    await until(POP, 'the pop-up after the typing', 10000);
    const waited = (Date.now() - t0) / 1000;
    assert.ok(waited >= 3.3 && waited <= 9, 'about 4 s after the last key: ' + waited.toFixed(1) + ' s');
    assert.equal((await shown()).q, 'Should the clip fold flat?');
    await press(`${POP}.querySelector('.q-other')`, 'Other'); await page.type('Only the top part');
    py(`with P.database() as db: Q.answer(db, sys.argv[2], dict(id=sys.argv[3], revision=0, answer=dict(yes=True)))`, PID, G);          // (another device)
    await sleep(6000);
    const s = await shown();
    assert.deepEqual([s.q, s.words], ['Should the clip fold flat?', 'Only the top part'], 'never replaced under the person: ' + JSON.stringify(s));
    await press(`${POP}.querySelector('.q-next')`, 'Next');
    await until(`${POP} && ${POP}.querySelector('.q-page h3').textContent==='Is the bar carbon?'`, 'on to the next question', 10000);
    assert.equal(item(await serverState(), G).answer.yes, true, 'the other device\'s answer stands');
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed', 5000);
    await js(`(t=>{t.select();})(document.getElementById('cht'))`); await page.key('Backspace');
  }],
  ['Q11 a pointer held on the 3D view keeps it waiting; a measurement card asked outside a batch: typed and closed asks first; it comes back once by itself after the delay; a page answered elsewhere goes; closed again, it stays', async () => {
    await js(`BoardQuestions.returnAfter=3`);
    const c = await js(`(r=>[r.left+r.width/2,r.top+r.height/2])(BoardViewer.canvas.getBoundingClientRect())`);
    await page.mouse('mouseMoved', c[0], c[1]);
    await page.mouse('mousePressed', c[0], c[1], { button: 'left', buttons: 1, clickCount: 1 });          // (a drag in the 3D view, held)
    py(`with P.database() as db: P.ask(db, sys.argv[2], 'Wall thickness of the lamp mount', 'Measure the wall where the clip bears.', 'width', 'mm', None, None)
Q.touch(sys.argv[2])`, PID);
    await sleep(7000);
    assert.equal(await js(`!!${POP}`), false, 'nothing while a pointer button is held');
    await page.mouse('mouseReleased', c[0], c[1], { button: 'left', buttons: 0, clickCount: 1 });
    await until(POP, 'the pop-up for the card once the button is up', 8000);
    assert.deepEqual([(await shown()).title, (await shown()).q], ['QUESTION 1 OF 2', 'Wall thickness of the lamp mount']);
    const sent = answers();
    await press(`${POP}.querySelector('form input[type=number]')`, 'the number'); await page.type('3');
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`document.querySelector('dialog.bd-confirm[open]')`, 'typed and not sent: it asks first', 5000);
    assert.equal(await js(`document.querySelector('dialog.bd-confirm[open] .bd-title').textContent`), 'Close without saving?');
    await press(`document.querySelector('dialog.bd-confirm[open] [data-bd-ok]')`, 'Discard');
    await until(`!${POP}`, 'closed', 5000);
    assert.equal(answers(), sent, 'closing sends nothing');
    const t0 = Date.now();
    await until(POP, 'back by itself after the delay', 15000);
    assert.ok(Date.now() - t0 >= 2000, 'after the delay, not at once');
    assert.equal((await shown()).title, 'QUESTION 1 OF 2');
    py(`with P.database() as db: Q.answer(db, sys.argv[2], dict(id=sys.argv[3], revision=0, answer=dict(yes=False)))`, PID, E);          // (another device)
    await until(`${POP} && ${POP}.querySelector('.bd-title').innerText==='QUESTION'`, 'the page answered elsewhere goes: one question left', 10000);
    assert.equal((await shown()).next, 'Done');
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed again', 5000);
    await sleep(8000);
    assert.equal(await js(`!!${POP}`), false, 'closed twice: it waits in NEEDS YOU');
    await js(`BoardQuestions.returnAfter=600`);
  }],
  ['Q12 Skip in a batch that still waits: the skipped question is one line in its batch (SKIPPED, no answer form), one fewer waits, the register holds its value', async () => {
    const r = ask([{ kind: 'yesno', title: 'Is the lamp over 200 g?', instructions: 'A heavier lamp needs a wider clip.', assume: { value: false, basis: 'Most bike lamps are light' } },
      { kind: 'yesno', title: 'Will a child ride with it?', instructions: 'Then no sharp edges.' }]);
    const [H] = r.items.map(x => x.id);
    await until(POP, 'the pop-up', 15000);
    assert.deepEqual([(await shown()).title, (await shown()).q], ['QUESTION 1 OF 3', 'Is the lamp over 200 g?'], 'the two new ones, then the card that waited');
    await until(`(document.querySelector('#approvals .apv-n')||{}).textContent==='3'`, 'three wait', 10000);
    await press(`${POP}.querySelector('.q-skip')`, 'Skip');
    await until(`${POP} && ${POP}.querySelector('.q-page h3').textContent==='Will a child ride with it?'`, 'the next page', 10000);
    const row = `document.querySelector('#needs-questions .q-batch[data-batch="${r.batch}"] .q-item[data-q="${H}"]')`;
    await until(`${row} && ${row}.querySelector('.q-done .q-sk')`, 'the skipped question as one line in its batch', 10000);
    assert.deepEqual(await js(`(w=>[w.querySelector('.q-done span').textContent,w.querySelector('.q-sk').textContent,!!w.querySelector('form,button,input')])(${row})`),
      ['Is the lamp over 200 g?', 'SKIPPED', false], 'one line, no answer form');
    await until(`(document.querySelector('#approvals .apv-n')||{}).textContent==='2'`, 'one fewer in NEEDS YOU', 10000);
    assert.ok(await js(`[...document.querySelectorAll('#needs-questions .q-reg .q-arow')].some(p=>p.textContent.includes('Is the lamp over 200 g?') && p.querySelector('b').textContent==='no' && p.querySelector('.q-ans'))`),
      'the register: the value in use (the fallback), answerable');
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed', 5000);
  }],
  ['Q13 past their deadline, closed questions no longer wait but stay queued: back behind the next new one with the value in use; Skip keeps it for good, Next answers late, Other gives words', async () => {
    assert.equal(answerRest(), 0, 'nothing waits');
    await until(`!document.querySelector('#approvals .apv-n')`, 'nothing counted in NEEDS YOU', 10000);
    const r = ask([
      { kind: 'yesno', title: 'Does the lamp have a quick release?', instructions: 'A quick release needs room above the bar.', assume: { value: false, basis: 'Most bike lamps clip straight on' } },
      { kind: 'text', title: 'What colour should the clip be?', instructions: 'Any colour you like.' },
      { kind: 'choice', title: 'Which side of the stem?', instructions: 'Where the lamp sits.', options: ['Left', 'Right'], assume: { value: 'Left', basis: 'Most riders mount it on the left' } }]);
    const [P1, P2, P3] = r.items.map(x => x.id);
    await until(POP, 'the pop-up', 15000);
    assert.equal((await shown()).title, 'QUESTION 1 OF 3');
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed', 5000);
    deadline(r.batch, -1);          // (the deadline passes: the agent goes on with the fallbacks; the page's next read of the state expires the batch)
    await until(`BoardQuestions.state().batches.some(b=>b.id==='${r.batch}'&&b.state==='expired')`, 'the deadline passed', 15000);
    const st = await serverState();
    assert.deepEqual([item(st, P1).state, item(st, P1).assumed.by, item(st, P2).state, item(st, P3).assumed.display], ['assumed', 'deadline', 'open', 'Left'],
      'the fallbacks are in use, no value for the text');
    assert.equal(st.counts.waiting, 0, 'they no longer wait: the count keeps its meaning');
    await until(`!document.querySelector('#approvals .apv-n')`, 'NEEDS YOU counts none of them', 10000);
    await sleep(6000);
    assert.equal(await js(`!!${POP}`), false, 'the deadline passing opens nothing by itself (no last call after it; the return is 10 minutes after the close)');
    const queued = await js(`JSON.parse(localStorage.getItem('questions-seen:${PID}'))`);
    assert.ok([P1, P2, P3].every(id => queued.includes(id)), 'still queued: ' + JSON.stringify(queued));
    ask([{ kind: 'yesno', title: 'Is there a rear light too?', instructions: 'Then the clip needs a second mount.' }]);
    await until(POP, 'the pop-up for the new question', 15000);
    assert.deepEqual([(await shown()).title, (await shown()).q], ['QUESTION 1 OF 4', 'Is there a rear light too?'], 'the new one first, then the three past their deadline');
    await press(`${POP}.querySelector('.q-yn button')`, 'Yes');
    await press(`${POP}.querySelector('.q-next')`, 'Next');
    await until(`${POP} && ${POP}.querySelector('.bd-title').innerText==='QUESTION 2 OF 4'`, 'the next page', 10000);
    assert.equal((await shown()).q, 'Does the lamp have a quick release?');
    assert.deepEqual(await inUse(), { text: 'In use: no', above: true }, 'the value in use, above the answer');
    await shot('questions-popup-5-in-use-1440');
    await press(`${POP}.querySelector('.q-skip')`, 'Skip');
    await until(`${POP} && ${POP}.querySelector('.bd-title').innerText==='QUESTION 3 OF 4'`, 'the next page', 10000);
    const p1 = item(await serverState(), P1);
    assert.deepEqual([p1.state, p1.assumed.value, p1.assumed.by, (p1.assumed.acknowledged || {}).by], ['assumed', false, 'deadline', 'owner'],
      'Skip keeps the value in use, recorded: ' + JSON.stringify(p1.assumed));
    const s3 = await shown();
    assert.deepEqual([s3.q, s3.other], ['What colour should the clip be?', false]);
    assert.deepEqual(await inUse(), { text: 'In use: nothing yet', above: true }, 'no value yet');
    await press(`${POP}.querySelector('textarea')`, 'the answer'); await page.type('Black, like the bar');
    await press(`${POP}.querySelector('.q-next')`, 'Next');
    await until(`${POP} && ${POP}.querySelector('.bd-title').innerText==='QUESTION 4 OF 4'`, 'the next page', 10000);
    const p2 = item(await serverState(), P2);
    assert.deepEqual([p2.state, p2.answer && p2.answer.text], ['answered', 'Black, like the bar'], 'Next answers it late');
    assert.equal((await shown()).next, 'Done');
    assert.deepEqual(await inUse(), { text: 'In use: Left', above: true });
    await press(`${POP}.querySelector('.q-other')`, 'Other'); await page.type('Under the bar, in the middle');
    await press(`${POP}.querySelector('.q-next')`, 'Done');
    await until(`!${POP}`, 'it closes itself after the last page', 10000);
    const p3 = item(await serverState(), P3);
    assert.deepEqual([p3.state, p3.answer && p3.answer.other], ['answered', 'Under the bar, in the middle'], 'Other: answered in words');
    await until(`[...document.querySelectorAll('#needs-questions .q-reg .q-arow')].some(p=>p.textContent.includes('Does the lamp have a quick release?') && p.querySelector('b').textContent==='no' && p.querySelector('.q-ans'))`,
      'the register keeps the skipped one with its ANSWER', 10000);
    ask([{ kind: 'yesno', title: 'Will you ride at night?', instructions: 'Then the lamp points lower.' }]);
    await until(POP, 'the pop-up for the next new question', 15000);
    assert.deepEqual([(await shown()).title, (await shown()).q], ['QUESTION', 'Will you ride at night?'], 'the skipped one never comes back');
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed', 5000);
  }],
  ['Q14 the return after a close survives a reload and a visit to another project: it comes back once when due, and never again', async () => {
    await js(`BoardQuestions.returnAfter=20`);
    ask([{ kind: 'yesno', title: 'Is the bar round where the clip goes?', instructions: 'Some bars are oval there.' }]);
    await until(POP, 'the pop-up', 15000);
    assert.deepEqual([(await shown()).title, (await shown()).q], ['QUESTION 1 OF 2', 'Is the bar round where the clip goes?']);
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed', 5000);
    const t0 = Date.now(), kept = await later();
    assert.ok(kept && kept.ids.length === 2 && kept.after === 20, 'the close is kept for this project: ' + JSON.stringify(kept));
    await page.reload(READY);
    if (Date.now() - t0 < 17000) assert.equal(await js(`!!${POP}`), false, 'a reload opens nothing before its time');
    await until(POP, 'back by itself after the reload, when due', 30000);
    assert.ok(Date.now() - t0 >= 18000, 'when due, not at the reload: ' + (Date.now() - t0) + ' ms');
    assert.deepEqual([(await shown()).title, (await shown()).q], ['QUESTION 1 OF 2', 'Is the bar round where the clip goes?'], 'where the person left it');
    assert.equal(await later(), null, 'once: the kept close is used');
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed again', 5000);
    await page.reload(READY);
    await sleep(8000);
    assert.equal(await js(`!!${POP}`), false, 'closed again: nothing by itself after a reload either');
    await js(`BoardQuestions.returnAfter=12`);
    ask([{ kind: 'yesno', title: 'Does the clip need a lock?', instructions: 'Against theft.' }]);
    await until(POP, 'the pop-up', 15000);
    assert.deepEqual([(await shown()).title, (await shown()).q], ['QUESTION 1 OF 3', 'Does the clip need a lock?']);
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed', 5000);
    const t1 = Date.now();
    await page.goto(board);          // (another project: the board)
    await until(`window.BoardQuestions && BoardQuestions.state()`, 'the board\'s questions', 20000);
    if (Date.now() - t1 < 14000) await sleep(14000 - (Date.now() - t1));
    assert.equal(await js(`!!${POP}`), false, 'another project shows nothing of this one');
    await page.goto(page$, READY);
    await until(POP, 'back by itself on the return to the project', 15000);
    assert.deepEqual([(await shown()).title, (await shown()).q], ['QUESTION 1 OF 3', 'Does the clip need a lock?']);
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed', 5000);
    await sleep(8000);
    assert.equal(await js(`!!${POP}`), false, 'once per close');
    assert.equal(answerRest(), 0, 'the rest answered on another device');
  }],
  ['Q15 words for where the person is: only the country and region are kept; the agent reads the words once, in its news, and then nothing holds them', async () => {
    const words = 'Near the coast, in the north';
    const loc = JSON.parse(py(`import project_queue, manufacturers, workshop
pid = sys.argv[2]
Q.place_refusal = lambda *a: None          # (asked here whatever the project needs: when it is asked has its own check, check_owner_place.py)
with P.database() as db:
    version, _ = manufacturers.location(db, pid)
    workshop.save(db, 'ship-to/' + pid, version, manufacturers.destination({}))
    mid, _ = project_queue.enqueue(db, pid, 'Find the shops.', 'popup-check-place-%s' % pid)
    db.execute("UPDATE project_message SET state='done',reply='Asked the owner.' WHERE id=?", (mid,))
    out = Q.ask(db, pid, mid, [dict(kind='location')], 30, 'the shops that deliver to you')
print(json.dumps(out['items'][0]['id']))`, PID));
    await until(POP, 'the pop-up', 15000);
    const s = await shown();
    assert.deepEqual([s.title, s.q, s.other], ['QUESTION', 'Where will you buy and use this?', true], 'Other on the location question too: ' + JSON.stringify(s));
    assert.equal(await js(`${POP}.querySelector('.q-priv').textContent`), 'Only the country and region are stored: they choose the shops and the delivered prices.');
    await press(`${POP}.querySelector('.q-other')`, 'Other'); await page.type(words);
    await press(`${POP}.querySelector('.q-next')`, 'Done');
    await until(`!${POP}`, 'it closes itself', 10000);
    const it = item(await serverState(), loc);
    assert.deepEqual([it.state, it.display], ['answered', 'answered in words'], 'the answer shows no words: ' + JSON.stringify(it));
    const before = JSON.parse(py(`import project_brief
pid, words = sys.argv[2], sys.argv[3]
with P.database() as db:
    print(json.dumps(dict(brief=any(words in s['text'] for s in project_brief.sources(db, pid)),
                          chat=[r[0] for r in db.execute('SELECT text FROM project_message WHERE project=?', (pid,)) if words in (r[0] or '')])))`, PID, words));
    assert.deepEqual(before, { brief: false, chat: [] }, 'no owner input and no message in the chat holds the words');
    const after = JSON.parse(py(`import project_queue, manufacturers
pid, words, loc = sys.argv[2], sys.argv[3], sys.argv[4]
with P.database() as db:
    mid, _ = project_queue.enqueue(db, pid, 'Continue.', 'popup-check-news-%s' % pid)
    news = Q.turn_context(db, pid, mid)['news'] or ''          # (the agent's next turn reads its news)
    db.execute("UPDATE project_message SET state='done',reply='Read.' WHERE id=?", (mid,))
    answer = db.execute('SELECT answer FROM ask_item WHERE project=? AND id=?', (pid, loc)).fetchone()[0]
    again = Q.turn_context(db, pid, mid)['news'] or ''
    version, _ = manufacturers.location(db, pid)
    manufacturers.save_destination(db, pid, dict(version=version, country='ES', subdivision=''))          # (its place again, for the steps after)
print(json.dumps(dict(news=words in news, answer=words in answer, again=words in again)))`, PID, words, loc));
    assert.deepEqual(after, { news: true, answer: false, again: false }, 'the agent reads them once, then they are gone');
  }],
  ['Q16 the dark theme; a 390x844 phone: full screen, the photo fits, 44 px targets, no sideways scroll', async () => {
    const points = [0.2, 0.45, 0.8, 0.55];
    await js(`localStorage.setItem('folding-board-theme','dark')`);
    await page.reload(READY);
    ask([{ kind: 'number', title: 'Bar diameter near the stem', instructions: 'Measure across the bar.', guide: 'diameter', unit: 'mm', photo, points }]);
    await until(POP, 'the pop-up in the dark theme', 15000);
    const alpha = await js(`(b=>b.length>3?b[3]:1)((getComputedStyle(${POP},'::backdrop').backgroundColor.match(/[\\d.]+/g)||[]).map(Number))`);
    assert.equal(await js(`document.documentElement.getAttribute('data-theme')`), 'dark');
    assert.ok(alpha >= 0.4 && alpha <= 0.75, 'the page behind dimmed (dark): ' + alpha);
    await until(`(i=>i&&i.complete&&i.naturalWidth>0)(${POP}.querySelector('figure.photo-guide img'))`, 'the photo', 15000);
    await shot('questions-popup-3-dark-1440');
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed', 5000);
    await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
    await page.reload(`window.BoardWork && window.BoardQuestions && BoardQuestions.state()`);          // (a phone shows the 3D first, the chat on its own tab)
    ask([{ kind: 'number', title: 'Bar diameter at the end', instructions: 'Measure across the bar.', guide: 'diameter', unit: 'mm', photo, points }]);
    await until(POP, 'the pop-up on the phone', 15000);
    await until(`(i=>i&&i.complete&&i.naturalWidth>0)(${POP}.querySelector('figure.photo-guide img'))`, 'the photo', 15000);
    const m = await js(`(()=>{const d=${POP},r=d.getBoundingClientRect(),i=d.querySelector('figure.photo-guide img').getBoundingClientRect(),v=d.querySelector('figure.photo-guide svg').getBoundingClientRect(),b=d.querySelector('.bd-body');
      const size=e=>{const q=e.getBoundingClientRect();return [Math.round(q.width),Math.round(q.height)]};
      return {dlg:[r.left,r.top,r.width,r.height],img:[i.left,i.right,i.width,i.height],svg:[v.left,v.right,v.width,v.height],skip:size(d.querySelector('.q-skip')),next:size(d.querySelector('.q-next')),
        other:size(d.querySelector('.q-other')),num:size(d.querySelector('form input[type=number]')),body:[b.scrollWidth,b.clientWidth],page:[document.documentElement.scrollWidth,innerWidth],
        focus:document.activeElement===d.querySelector('.q-next')};})()`);
    assert.deepEqual(m.dlg.map(Math.round), [0, 0, 390, 844], 'full screen: ' + JSON.stringify(m.dlg));
    assert.ok(m.img[0] >= 0 && m.img[1] <= 390 && m.img[3] <= 844 * 0.41, 'the photo fits: ' + JSON.stringify(m.img));
    m.img.forEach((v, k) => assert.ok(Math.abs(v - m.svg[k]) <= 1, 'the marks on the photo: ' + JSON.stringify(m)));
    for (const k of ['skip', 'next']) assert.ok(m[k][0] >= 44 && m[k][1] >= 44, k + ': a 44 px target ' + m[k]);
    for (const k of ['other', 'num']) assert.ok(m[k][1] >= 44, k + ': 44 px high ' + m[k]);
    assert.ok(m.body[0] <= m.body[1] + 1 && m.page[0] <= m.page[1] + 1, 'no sideways scroll: ' + JSON.stringify([m.body, m.page]));
    assert.ok(m.focus, 'on a phone the focus is on Next (no keyboard over the photo)');
    await shot('questions-popup-4-dark-phone');
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed', 5000);
  }],
  ['Q17 the board: a measurement card from its console comes up the same way', async () => {
    await page.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await page.goto(board);
    await until(`window.BoardQuestions && BoardQuestions.state()`, 'the board\'s questions', 20000);
    await sleep(3000);
    assert.equal(await js(`!!${POP}`), false, 'what waited on the board stays in NEEDS YOU');
    const title = 'Gap at the hinge pin (check ' + Date.now().toString(36) + ')';
    BOARDQ = py(`with P.database() as db: print(P.ask(db, P.BOARD, sys.argv[2], 'Between the hinge leaves.', 'width', 'mm', None, None))
Q.touch(P.BOARD)`, title);
    await until(POP, 'the pop-up on the board', 20000);
    assert.equal((await shown()).q, title, 'the new card first');
    await press(`${POP}.querySelector('[data-dialog-close]')`, 'X');
    await until(`!${POP}`, 'closed', 5000);
  }],
]);
if (BOARDQ) try { py(`with P.database() as db: db.execute('DELETE FROM question WHERE id=? AND project=? AND value IS NULL', (sys.argv[2], P.BOARD))
Q.touch(P.BOARD)`, BOARDQ); } catch (e) { console.log('  (cleanup of the board\'s card: ' + e.message + ')'); }          // (the board's data as it was)
// the project this check made: its turns ended (no worker), then archived and deleted (a second run starts as the first did)
try {
  py(`with P.database() as db: db.execute("UPDATE project_message SET state='done',reply='Ended by the check.' WHERE project=? AND state IN ('pending','queued')", (sys.argv[2],))`, PID);
  await page.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await page.goto(base + '/projects', LIB);
  const token = await libToken();
  await js(`fetch('/projects/archive',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({id:${JSON.stringify(PID)},archived:true})})`);
  const gone = await js(`fetch('/projects/delete',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({id:${JSON.stringify(PID)}})}).then(r=>r.status)`);
  if (gone !== 200) console.log('  (cleanup: delete answered ' + gone + ')');
} catch (e) { console.log('  (cleanup: ' + e.message + ')'); }
if (shots.length) console.log('pictures:\n  ' + shots.join('\n  '));
await page.close();
process.exit(failed ? 1 : 0);
