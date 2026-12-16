/* new-project.js (13 Dec) — New project on the Projects page: one full-screen capture page, made mainly for a phone and meant to feel like a native
   app: it opens at once and asks for the camera; a press on the button records, a tap takes a picture; then, as when sending a video to someone, a
   small chat composer under the preview (attachments, the send button on the right); a small gallery button at the bottom left, next to the
   shutter, uploads pictures or other files instead, as the project's start.
     ask       the camera request: one line, one button (once the camera is allowed: wait, black, until it shows)
     live      the camera (the back one on a phone); the gallery at the bottom left (pictures, videos, any files); the shutter in the middle: a tap
               takes a photo, a press records a video with its sound for as long as it is held (two minutes at most)
     review    what was taken (a video plays) with the composer under it: attachments, one text field, Send on the right
     nocam     no camera, or it was not allowed: one line and the gallery
     fallback  a page served over plain http (a phone on the Wi-Fi) has no live camera in the browser: its shutter opens the phone's own camera
               for a photo, and the record button on the right for a video (15 Dec: on Android, one button for both, accepting image/* and
               video/*, opened the camera for photos only)
   Send makes the project with a placeholder name (the brief agent names it from what was sent: brief_editor.py), puts the photo or video and the
   attachments into its brief, the words as its description, starts the brief's preparation and opens the project with its brief. Back closes it. */
(() => {
  'use strict';
  const HOLD = 300, LIMIT = 120;          // (a press longer than HOLD ms records; a video ends by itself after LIMIT s)
  const token = document.querySelector('meta[name="project-token"]')?.content || '';
  // (13 Dec) the project's first message to its agent, sent with Send (the owner's own words are in the brief: the video, pictures, files and text)
  const START = 'Start my project from what I just sent. First tell me by when you expect the first 3D model (eta), ask me here only what you must know, then start drawing it.';
  const TYPES = ['video/mp4;codecs=avc1.42E01E,mp4a.40.2', 'video/mp4;codecs=avc1,mp4a.40.2', 'video/mp4', 'video/webm;codecs=vp9,opus', 'video/webm;codecs=vp8,opus', 'video/webm'];          // (MP4 first: the brief agent reads it on any Mac)
  const svg = (name, cls = '') => UIKit.icon(name === 'clip' ? 'attach' : name, { class: cls });          // (the kit's icons, ui-kit.js)
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };

  const root = el('section', 'np'); root.id = 'new-project'; root.hidden = true;
  root.setAttribute('role', 'dialog'); root.setAttribute('aria-modal', 'true'); root.setAttribute('aria-label', 'New project');
  root.innerHTML = '<div class="np-stage"><video class="np-live" playsinline muted autoplay></video><div class="np-shot"></div><div class="np-flash"></div>' +
    '<div class="np-center">' + svg('camera', 'np-mark') + '<p class="np-line"></p><button type="button" class="btn primary np-allow">Allow camera</button>' +
    '<label class="btn primary np-pick">' + svg('images') + '<span>Choose files</span><input type="file" multiple aria-label="Choose pictures, videos or files"></label></div>' +
    '<div class="np-top"><button type="button" class="np-back" aria-label="Back">' + svg('back') + '</button><span class="np-rec" role="timer"><i></i><b>0:00</b></span></div>' +
    '<div class="np-bar"><label class="np-gallery">' + svg('images') + '<input type="file" multiple aria-label="Choose pictures, videos or files"></label>' +
    '<button type="button" class="np-shutter" aria-label="Take a photo. Hold to record a video"><i></i></button>' +
    '<label class="np-shutter np-native"><i></i><input type="file" accept="image/*" capture="environment" aria-label="Take a photo"></label>' +
    '<label class="np-video" title="Record a video">' + svg('video') + '<input type="file" accept="video/*" capture="environment" aria-label="Record a video"></label></div></div>' +
    '<form class="np-compose" novalidate><ul class="np-files" hidden></ul><div class="np-row">' +
    '<label class="ib np-attach">' + svg('clip') + '<input type="file" multiple aria-label="Attach files"></label>' +
    '<textarea class="np-text" rows="1" maxlength="20000" placeholder="Say what you need" aria-label="Say what you need"></textarea>' +
    '<button type="submit" class="ib np-send" aria-label="Send">' + svg('send') + '</button></div>' +
    '<progress class="np-progress" max="100" hidden></progress><p class="np-status" role="status"></p></form>';
  document.body.append(root);
  const $ = sel => root.querySelector(sel);
  const view = $('.np-live'), shot = $('.np-shot'), back = $('.np-back'), shutter = $('button.np-shutter'), line = $('.np-line'), allow = $('.np-allow');
  const form = $('.np-compose'), text = $('.np-text'), list = $('.np-files'), bar = $('.np-progress'), status = $('.np-status'), clock = $('.np-rec b');

  let state = '', base = '', stream = null, recorder = null, started = 0, tick = 0, hold = 0, pressed = false, main = null, extras = [], made = null, busy = false, origin = null, pushed = false;
  const outside = () => [document.querySelector('header.bar'), document.querySelector('main')].filter(Boolean);
  const live = () => window.isSecureContext && !!navigator.mediaDevices?.getUserMedia;
  const fine = () => matchMedia('(pointer: fine)').matches;
  const kindOf = f => /^image\//.test(f.type) || /\.(jpe?g|png|gif|webp|heic|heif|avif)$/i.test(f.name) ? 'image' : /^video\//.test(f.type) || /\.(mp4|mov|m4v|webm)$/i.test(f.name) ? 'video' : 'file';
  const stamp = what => { const d = new Date(), p = n => String(n).padStart(2, '0'); return what + '-' + d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + '-' + p(d.getHours()) + p(d.getMinutes()) + p(d.getSeconds()); };
  const say = words => { status.textContent = words || ''; };
  function set(next) {
    state = next; root.dataset.state = next;
    line.textContent = next === 'nocam' ? 'No camera access' : 'Show what you need';
    back.setAttribute('aria-label', next === 'review' ? 'Discard' : 'Back'); back.innerHTML = svg(next === 'review' ? 'close' : 'back');
  }

  // ---- open and close ----
  async function open(o = {}) {
    if (!root.hidden) return;
    origin = o.origin || document.activeElement; reset(); root.hidden = false; fit();
    for (const n of outside()) n.inert = true;
    history.pushState({ newProject: 1 }, ''); pushed = true;          // (a phone's own back closes it)
    if (!live()) { set(base = 'fallback'); $('.np-native input').focus(); return; }
    let known = 'prompt';
    try { known = (await navigator.permissions.query({ name: 'camera' })).state; } catch { /* not asked yet */ }
    if (known === 'granted') { set('wait'); camera(); }          // (allowed before: straight to the camera)
    else if (known === 'denied') { set(base = 'nocam'); $('.np-pick input').focus(); }
    else { set('ask'); allow.focus(); }
  }
  function close() {
    finishRecording(); stop(); reset(); root.hidden = true; pushed = false;
    for (const n of outside()) n.inert = false;
    if (origin?.isConnected) origin.focus();
  }
  function leave() { if (busy) return; if (pushed) history.back(); else close(); }
  addEventListener('popstate', () => { if (root.hidden) return; if (busy) history.pushState({ newProject: 1 }, ''); else { pushed = false; close(); } });
  addEventListener('pagehide', stop);          // (the camera's light goes off when the page is left)
  addEventListener('pageshow', e => { if (e.persisted && !root.hidden) { pushed = false; close(); } });
  back.onclick = () => { if (busy) return; if (state === 'review') discard(); else leave(); };
  root.addEventListener('keydown', e => { if (e.key === 'Escape' && !e.defaultPrevented) { e.preventDefault(); back.click(); } });
  const vv = window.visualViewport;          // (a phone's keyboard: the page fits what stays visible, the composer above the keys)
  function fit() { if (root.hidden || !vv) return; root.style.top = vv.offsetTop + 'px'; root.style.height = vv.height + 'px'; }
  vv?.addEventListener('resize', fit); vv?.addEventListener('scroll', fit);

  // ---- the camera ----
  async function camera() {
    allow.disabled = true;
    const video = { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } };
    try {
      try { stream = await navigator.mediaDevices.getUserMedia({ video, audio: true }); }
      catch { stream = await navigator.mediaDevices.getUserMedia({ video }); }          // (no microphone, or it was not allowed: a video without sound)
    } catch { allow.disabled = false; if (!root.hidden) { set(base = 'nocam'); $('.np-pick input').focus(); } return; }
    allow.disabled = false;
    if (root.hidden) { stop(); return; }
    view.srcObject = stream; view.play().catch(() => {});
    set(base = 'live'); shutter.focus({ preventScroll: true });
  }
  function stop() { if (stream) for (const t of stream.getTracks()) t.stop(); stream = null; view.srcObject = null; }
  allow.onclick = camera;
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) { if (state === 'recording') finishRecording(); return; }
    if (!root.hidden && state === 'live' && !stream?.getVideoTracks().some(t => t.readyState === 'live')) camera();          // (a phone stops the camera in the background)
  });
  async function photo() {
    const w = view.videoWidth, h = view.videoHeight;
    if (!w || !h) return;
    const c = el('canvas'); c.width = w; c.height = h; c.getContext('2d').drawImage(view, 0, 0, w, h);
    const flash = $('.np-flash'); flash.classList.add('on'); requestAnimationFrame(() => requestAnimationFrame(() => flash.classList.remove('on')));
    const blob = await new Promise(done => c.toBlob(done, 'image/jpeg', 0.92));
    if (blob && state === 'live') review(new File([blob], stamp('photo') + '.jpg', { type: 'image/jpeg' }));
  }
  function record() {
    if (!window.MediaRecorder || !stream) { photo(); return; }
    const type = TYPES.find(t => MediaRecorder.isTypeSupported(t)) || '', chunks = [];
    let rec;
    try { rec = new MediaRecorder(stream, type ? { mimeType: type, videoBitsPerSecond: 4e6 } : {}); } catch { rec = new MediaRecorder(stream); }
    rec.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
    rec.onstop = () => {
      clearInterval(tick); recorder = null;
      const kind = (rec.mimeType || type || 'video/webm').split(';')[0], blob = new Blob(chunks, { type: kind });
      if (root.hidden) return;
      if (blob.size) review(new File([blob], stamp('video') + (kind === 'video/mp4' ? '.mp4' : '.webm'), { type: kind })); else set('live');
    };
    recorder = rec; rec.start(1000); started = Date.now(); set('recording'); clock.textContent = '0:00';
    tick = setInterval(() => {
      const s = Math.floor((Date.now() - started) / 1000); clock.textContent = Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
      if (s >= LIMIT) finishRecording();
    }, 250);
  }
  function finishRecording() { if (recorder && recorder.state !== 'inactive') recorder.stop(); }
  // the shutter: a tap is a photo, a press records while it is held (a pointer, or Space / Enter held)
  function press() {
    if (state !== 'live' || pressed) return;
    pressed = true; hold = setTimeout(() => { if (pressed) record(); }, HOLD);
  }
  function release(take) {
    if (!pressed) return;
    pressed = false; clearTimeout(hold);
    if (state === 'recording') finishRecording(); else if (take && state === 'live') photo();
  }
  shutter.addEventListener('pointerdown', e => { if (e.button) return; e.preventDefault(); shutter.setPointerCapture(e.pointerId); press(); });
  shutter.addEventListener('pointerup', () => release(true));
  shutter.addEventListener('pointercancel', () => release(false));
  shutter.addEventListener('contextmenu', e => e.preventDefault());
  shutter.addEventListener('keydown', e => { if ((e.key === ' ' || e.key === 'Enter') && !e.repeat) { e.preventDefault(); press(); } });
  shutter.addEventListener('keyup', e => { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); release(true); } });

  // ---- what was taken or chosen, and the composer ----
  function review(file) {
    drop(); main = { file, url: URL.createObjectURL(file), kind: kindOf(file) };
    paint(); set('review'); say('');
    if (fine()) text.focus({ preventScroll: true }); else $('.np-send').focus({ preventScroll: true });          // (a phone's keyboard opens only when its owner taps the field)
  }
  function paint() {
    shot.replaceChildren();
    if (!main) return;
    if (main.kind === 'image') {
      const im = el('img'); im.alt = ''; im.src = main.url; im.onerror = () => { main.kind = 'file'; paint(); }; shot.append(im);          // (a picture this browser cannot show: its name)
    } else if (main.kind === 'video') {
      const v = el('video'); v.src = main.url; v.playsInline = true; v.loop = true; v.controls = true; shot.append(v);
      v.play().catch(() => { v.muted = true; v.play().catch(() => {}); });
    } else {
      const card = el('div', 'np-card'); card.innerHTML = svg('file', 'np-mark'); card.append(el('span', '', main.file.name)); shot.append(card);
    }
  }
  function files() {
    list.replaceChildren(...extras.map((f, i) => {
      const li = el('li'), x = el('button', 'np-x'); x.type = 'button'; x.setAttribute('aria-label', 'Remove ' + f.name); x.innerHTML = svg('close');
      x.onclick = () => { extras.splice(i, 1); files(); };
      li.insertAdjacentHTML('beforeend', svg(kindOf(f) === 'image' ? 'camera' : kindOf(f) === 'video' ? 'video' : 'file')); li.append(el('span', '', f.name), x); return li;
    }));
    list.hidden = !extras.length;
  }
  function picked(input) {
    const chosen = [...input.files]; input.value = '';
    if (!chosen.length) return;
    if (state === 'review') { extras.push(...chosen); files(); return; }
    const first = Math.max(0, chosen.findIndex(f => kindOf(f) !== 'file'));          // (the first picture or video shows large; the rest are attachments)
    extras = chosen.filter((_, i) => i !== first); files(); review(chosen[first]);
  }
  for (const input of root.querySelectorAll('input[type=file]')) input.addEventListener('change', () => picked(input));
  function drop() { if (main) URL.revokeObjectURL(main.url); main = null; shot.replaceChildren(); }
  function discard() { drop(); extras = []; files(); text.value = ''; size(); say(''); made = null; set(base || 'live'); if (state === 'live') shutter.focus(); }
  function reset() { drop(); extras = []; files(); made = null; busy = false; root.classList.remove('busy'); text.value = ''; size(); say(''); bar.hidden = true; }
  function size() { text.style.height = ''; text.style.height = Math.min(text.scrollHeight + 2, innerHeight * 0.3) + 'px'; }
  text.addEventListener('input', size);
  text.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && fine()) { e.preventDefault(); form.requestSubmit(); } });

  // ---- Send: the project, its inputs, the brief's preparation, then the project ----
  async function post(path, data, key) {
    const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Project-Token': key }, body: JSON.stringify(data) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw Error(j.error || 'It was not sent. Try again.');
    return j;
  }
  function upload(path, file, label) {
    return new Promise((done, fail) => {
      const q = new XMLHttpRequest(); q.open('POST', path + 'upload?name=' + encodeURIComponent(file.name)); q.setRequestHeader('X-Project-Token', made.token);
      q.upload.onprogress = e => { if (e.lengthComputable) { bar.value = Math.round(e.loaded * 100 / e.total); say(label + ' · ' + bar.value + ' %'); } };
      q.onerror = q.onabort = () => fail(Error('Sending stopped. Try again.'));
      q.onload = () => { if (q.status === 201) return done(); let m = 'It was not sent. Try again.'; try { m = JSON.parse(q.responseText).error || m; } catch { /* that message */ } fail(Error(m)); };
      bar.value = 0; bar.hidden = false; say(label); q.send(file);
    });
  }
  form.addEventListener('submit', async e => {
    e.preventDefault();
    if (busy) return;
    const all = [main?.file, ...extras].filter(Boolean), words = text.value.trim();
    if (!all.length && !words) return;
    const big = all.find(f => f.size > 1024 ** 3);
    if (big) { say(big.name + ' is over 1 GiB.'); return; }
    busy = true; root.classList.add('busy'); say('');
    try {
      if (!made) made = { ...(await post('/projects', {}, token)), sent: new Set(), noted: false };          // (no name: the brief agent names it)
      const path = '/p/' + made.id + '/';
      for (const f of all) if (!made.sent.has(f)) { await upload(path, f, (made.sent.size + 1) + '/' + all.length); made.sent.add(f); }
      if (words && !made.noted) { await post(path + 'notes', { text: words }, made.token); made.noted = true; }
      const record = await (await fetch(path + 'brief/record', { cache: 'no-store' })).json();
      if (record.version) await post(path + 'brief/prepare', { version: record.version }, made.token).catch(() => {});          // (else the brief pop-up starts it)
      // (13 Dec: Send starts the design at once and opens the 3D view, with the agent's expected finish time and its questions in the chat) the
      // agent's first turn is queued at once (it waits for the brief, then designs); the project opens on its 3D view with the chat
      if (!made.started) { await post(path + 'chat', { text: START, nonce: 'start-' + made.id, attachments: [] }, made.token); made.started = true; }
      say('Opening…'); location.replace(path + '#ws=design');
    } catch (err) { say(err.message); busy = false; root.classList.remove('busy'); bar.hidden = true; }
  });

  window.NewProject = { open };
})();
