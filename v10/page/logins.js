/* logins.js (12 Dec) — Settings, LOGINS: the supplier logins the agent may use to get quotes (never to order or pay). The password goes from this
   field straight to the builder, which puts it in this computer's system keychain (logins.py) and never sends it back: the page only ever gets the
   supplier, the user name, the use (quotes only), where it is kept and the last test. Only suppliers whose catalog entry says a quote needs a login
   are offered, those whose driver signs in first. Each saved login: Test (the keychain still has it; the supplier's driver signs in when it can,
   'Signing in to X…' while it runs) and Remove (the dialog standard's confirmation first). Its texts wrap on a phone: never cut.
     mountLogins(panel, {focus})   the tab's rows (settings.js mounts it the first time LOGINS shows); focus 'add' or a supplier id */
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const when = t => { try { return new Date(t).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }); } catch (e) { return ''; } };

function testText(t) {                                              // (the date of the test: in the status's tooltip)
  if (!t) return ['muted', 'Not tested'];
  if (t.level === 'signed-in') return ['g', 'Signed in'];
  if (t.level === 'stored') return ['w', 'Stored, sign-in not tried'];
  return ['r', t.level === 'refused' ? 'Refused' : 'Not found'];
}

function needText(o) {                                             // (what a login is needed for; a driver that does not sign in yet: said plainly)
  if (!o) return '';
  return 'Needed for ' + o.loginFor + (o.signs ? '' : ' · not used yet: no driver signs in to ' + o.name);
}

function rows(s, msg) {
  const st = s.store || {}, saved = s.logins || [], have = new Set(saved.map(l => l.supplier));
  const free = (s.offered || []).filter(o => !have.has(o.supplier || o.id));
  let h = '<div class="sg" data-focus="store"><label>' + (st.ok ? 'Kept in' : 'Logins') + '</label><span class="' + (st.ok ? '' : 'r') + '">' +
    esc(st.ok ? st.name + ' · on this computer · ' + (s.use || 'Quotes only') : st.why) + '</span></div>';
  for (const l of saved) {
    const [c, t] = testText(l.test);
    h += '<div class="sg lg-row" data-focus="' + esc(l.supplier) + '" data-sid="' + esc(l.supplier) + '"><label title="' + esc(l.name) + '">' + esc(l.name) + '</label>' +
      '<span class="lg-who"><b>' + esc(l.user) + '</b> · ' + esc(l.useText || 'Quotes only') + ' · <span class="' + c + '" title="' + esc(l.test ? 'Tested ' + when(l.test.at) : '') + '">' + esc(t) + '</span></span>' +
      '<span class="lg-acts"><button type="button" class="btn" data-lg="test" ' + (s.here ? '' : 'disabled ') + 'aria-label="Test the ' + esc(l.name) + ' login">Test</button>' +
      '<button type="button" class="btn" data-lg="remove" ' + (s.here ? '' : 'disabled ') + 'aria-label="Remove the ' + esc(l.name) + ' login">Remove</button></span>' +
      (l.test && l.test.text ? '<small>' + esc(l.test.text) + '</small>' : '') + '</div>';
  }
  if (!st.ok) return h;
  if (!s.here) return h + '<div class="sg"><label>Add</label><span class="muted">On the computer that runs the builder</span></div>';
  if (!free.length) return h + (saved.length ? '' : '<div class="sg"><label>Add</label><span class="muted">No supplier in the catalog needs a login to quote</span></div>');
  h += '<div class="sg" data-focus="add"><label for="lg-sup">Supplier</label><select id="lg-sup">' + free.map(o =>
    '<option value="' + esc(o.id) + '">' + esc(o.name) + '</option>').join('') + '</select></div>';
  h += '<div class="sg"><label for="lg-user">User name</label><input id="lg-user" type="text" autocomplete="off" spellcheck="false" maxlength="128"></div>';
  h += '<div class="sg"><label for="lg-pass">Password</label><input id="lg-pass" type="password" autocomplete="off" maxlength="256"></div>';
  h += '<div class="sg lg-save"><label></label><small id="lg-for" class="' + (msg ? 'r' : '') + '">' + esc(msg || needText(free[0])) + '</small>' +
    '<button type="button" class="btn primary" data-lg="save">Save</button></div>';
  return h;
}

export function mountLogins(panel, o) {
  let S = null, busy = false, msg = '';
  const draw = (keep) => {
    const u = panel.querySelector('#lg-user'), sup = panel.querySelector('#lg-sup'), val = keep && u ? u.value : '', pick = keep && sup ? sup.value : '';
    panel.innerHTML = rows(S, msg);
    if (val) panel.querySelector('#lg-user').value = val;
    const s2 = panel.querySelector('#lg-sup'); if (pick && s2 && [...s2.options].some(x => x.value === pick)) s2.value = pick;
    hint();
  };
  const hint = () => {
    const sup = panel.querySelector('#lg-sup'), f = panel.querySelector('#lg-for'); if (!sup || !f || msg) return;
    const one = (S.offered || []).find(x => x.id === sup.value); f.textContent = needText(one); f.title = f.textContent;
  };
  const load = () => fetch('/logins', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json().then(d => { if (!r.ok) throw Error(d.error || r.status); return d; }));
  const post = (what, body) => fetch('/logins/' + what, { method: 'POST', credentials: 'same-origin', cache: 'no-store',
    headers: { 'Content-Type': 'application/json', 'X-Project-Token': S.token }, body: JSON.stringify(body) })
    .then(r => r.json().then(d => { if (!r.ok) throw Error(d.error || ('error ' + r.status)); return d; }));
  const act = (what, body, keep) => {
    if (busy) return; busy = true; msg = '';
    panel.querySelectorAll('[data-lg]').forEach(b => { b.disabled = true; });
    return post(what, body).then(d => { S = d; draw(keep); }).catch(e => { msg = String(e && e.message || e); draw(true); })
      .finally(() => { busy = false; });
  };
  panel.addEventListener('change', e => { if (e.target.id === 'lg-sup') { msg = ''; hint(); } });
  panel.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.target.id === 'lg-pass' || e.target.id === 'lg-user')) { e.preventDefault(); save(); } });
  panel.addEventListener('click', e => {
    const b = e.target.closest && e.target.closest('[data-lg]'); if (!b || b.disabled) return;
    const sid = (b.closest('[data-sid]') || {}).dataset ? b.closest('[data-sid]')?.dataset.sid : '';
    const k = b.dataset.lg;
    if (k === 'save') return save();
    if (k === 'test') {                                             // (a sign-in can take a minute: the row says what is happening)
      const one = (S.logins || []).find(l => l.supplier === sid), st = b.closest('[data-sid]').querySelector('.lg-who > span');
      if (st) { st.className = 'muted'; st.removeAttribute('title'); st.textContent = one && one.signs ? 'Signing in to ' + one.name + '…' : 'Checking the keychain…'; }
      return act('test', { supplier: sid });
    }
    if (k === 'remove') {                                           // (the dialog standard's confirmation: Keep is focused, Remove removes)
      const one = (S.logins || []).find(l => l.supplier === sid), name = one ? one.name : sid;
      return BoardDialogs.confirm('Remove the ' + name + ' login?', { origin: b, detail: 'It leaves this computer\'s keychain. Quotes that need it stop.', ok: 'Remove', cancel: 'Keep' })
        .then(yes => { if (yes) act('remove', { supplier: sid }); });
    }
  });
  function save() {
    const sup = panel.querySelector('#lg-sup'), u = panel.querySelector('#lg-user'), p = panel.querySelector('#lg-pass');
    if (!sup || !u || !p) return;
    const body = { supplier: sup.value, user: u.value.trim(), secret: p.value };
    p.value = '';                                                     // (the password leaves the page's field at once, whatever the answer)
    if (!body.user || !body.secret) { msg = !body.user ? 'Enter the user name' : 'Enter the password'; draw(true); (body.user ? panel.querySelector('#lg-pass') : panel.querySelector('#lg-user'))?.focus(); return; }
    act('save', body, false);
  }
  load().then(d => {
    S = d; draw(false);
    const f = o && o.focus, t = f && panel.querySelector('[data-focus="' + CSS.escape(f) + '"]');
    if (t) { t.scrollIntoView({ block: 'nearest' }); const c = t.querySelector('select,input,button'); if (c) c.focus({ preventScroll: true }); }
  }).catch(e => { panel.innerHTML = '<div class="sg"><label>Logins</label><span class="r">' + esc(String(e && e.message || e)) + '</span></div>'; });
}
