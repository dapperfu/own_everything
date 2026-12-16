  /* restart.js — (12 Dec, D13: after a code merge, an item the user clicks when it suits them) (13 Dec: on the platform's own page too, not only
     in the projects) The code under the running server changed since it started (serve.py CodeWatch, GET /api/server: stale): ONE item,
     'The builder was updated' with RESTART, in the Activity of the board and of a project (work8.js) and at the top of the Projects page
     (projects.js). RESTART (POST /api/restart with the page's token) runs the server again; the
     page waits for the new start and reloads. It never restarts by itself. While a stress run runs, or the console with old code answers, RESTART waits
     and the item says why (held). One copy: work8.js takes it in at its shared-restart mark (review_page.py), the Projects page loads it as a script.
     headers(): the page's token header; body(): what the POST says; changed(): draw the item again; restarted(): the server started anew elsewhere. */
  function serverRestart(headers, body, changed, restarted) {
    var S = { started: 0, stale: false, going: false, err: '' };
    S.watch = function () {
      if (document.hidden || S.going) return;
      fetch('/api/server', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (s) {
        if (!s || S.going) return;
        if (!S.started) S.started = s.started;
        else if (s.started !== S.started && restarted) restarted();          // (restarted from another tab)
        if (!!s.stale !== S.stale) { S.stale = !!s.stale; changed(); }
      }).catch(function () {});
    };
    S.restart = function () {
      if (S.going) return;
      S.going = true; S.err = ''; changed();
      var fail = function (why) { S.going = false; S.err = why; changed(); };
      fetch('/api/restart', { method: 'POST', headers: Object.assign({ 'Content-Type': 'application/json' }, headers()), body: JSON.stringify(body()) })
        .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok) throw Error(j.error || 'HTTP ' + r.status); return j; }); })
        .then(function (j) {
          var was = j.started || S.started, t0 = Date.now();
          (function wait() {                                            // (the new server answers with a new start time: the page reloads with its token)
            var again = function () { if (Date.now() - t0 < 120000) setTimeout(wait, 700); else fail('The builder did not come back: start the dashboard again.'); };
            fetch('/api/server', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; })
              .then(function (s) { if (s && s.started !== was) location.reload(); else if (s && s.held) fail(s.held); else again(); }, again);          // (held: it did not go ahead, and why)
          })();
        }, function (e) { fail(e.message); });
    };
    S.item = function () {                                              // the item ('' while the server is up to date); its button has data-act="restart"
      if (!S.stale) return '';
      var esc = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
      return '<div class="bc need" id="need-restart"><div class="bt">The builder was updated</div>' + (S.err ? '<div class="ba" role="alert">' + esc(S.err) + '</div>' : '') +
        '<div class="qa"><button class="btn prim" type="button" data-act="restart"' + (S.going ? ' disabled' : '') + '>' + (S.going ? 'RESTARTING…' : 'RESTART') + '</button></div></div>';
    };
    return S;
  }
