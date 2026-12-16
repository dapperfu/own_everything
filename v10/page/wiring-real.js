/* wiring-real.js - the realistic wiring drawing beside the schematic (12 Dec: a realistic option, like real wiring diagrams: a drawing of each
   component with where its exits are, so it is easier to see how to wire things).
   Generic: drawn from the guide variant's electrical model (page/wiring_model.py: every terminal's exit point and the way its wire leaves, from the
   wiring solve) and the model's own CAD solids in the page (BoardViewer.partMesh):
   - each component as it is: its triangles seen from the side its wires leave, flat-shaded in its own colour, its outline in the page's ink, its
     B-rep creases; the parts stand in the schematic's columns (from the energy source outwards), each turned so its exits face what they meet;
   - the view never puts two of a part's terminals on one spot: an axis view whose terminals stand apart, else a 3/4 view; a part whose terminals sit
     close is drawn larger, so each one reads (its real size in mm under its name);
   - its terminals where they really are on it; where the solve's box goes past the part's solid (a mated pair whose other half has no solid), that
     box is drawn dashed, so every terminal sits on the part as drawn;
   - every wire from its real exit to the other one, leaving each terminal the way it really leaves, in its insulation colour and as thick as its
     insulation, with its id, gauge and cut length; a part that plugs into another with no wire, dashed;
   - every word on top of the wires and never on another word, a pad or a wire's first stretch: a terminal's name inside its part against its exit,
     else beside it, else its short id, else further out on a thin leader to its pad; a wire's tag on its curve, else beside it on a leader.
   The parts' pictures are kept per view, scale and ink, so the drawing comes back at once for a theme or a kit seen before.
   wiring.js shows it with one switch (SCHEMATIC | REALISTIC) and makes a pick in it a pick everywhere (the same data-wire / data-comp groups). */
(function () {
  'use strict';
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function short(t) { return String(t || '').split(' (')[0].trim(); }
  function trunc(s, n) { s = String(s || ''); return s.length > n ? s.slice(0, n - 1) + '…' : s; }
  function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  function cross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
  function sub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
  function scl(a, k) { return [a[0] * k, a[1] * k, a[2] * k]; }
  function unit(a) { var l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; }
  function hexRGB(h) { h = String(h || '#888888'); return [1, 3, 5].map(function (i) { return parseInt(h.slice(i, i + 2), 16) || 0; }); }
  var AXES = [[0, 1, 0], [0, -1, 0], [1, 0, 0], [-1, 0, 0], [0, 0, 1], [0, 0, -1]];          // (the views a part may be drawn from: toward the viewer; looking down first)
  var OBLIQUE = (function () {          // (the 3/4 views: two axes at 45°, then the corners; only when no axis view keeps the terminals apart)
    var out = [], a, b, i;
    for (a = 0; a < 3; a++) for (b = a + 1; b < 3; b++) for (i = 0; i < 4; i++) { var v = [0, 0, 0]; v[a] = i & 1 ? -1 : 1; v[b] = i & 2 ? -1 : 1; out.push(unit(v)); }
    for (i = 0; i < 8; i++) out.push(unit([i & 1 ? -1 : 1, i & 2 ? -1 : 1, i & 4 ? -1 : 1]));
    return out;
  })();
  var GAPX = 128, GAPY = 52, TOP = 98, LEFT = 24, Q = 3;          // (px between columns and between parts, the title's room, the pictures' supersampling)
  var NEED = 12, MAXPX = 340;          // (px: two terminals of a part at least this far apart; a part drawn larger for that, up to this size)
  var LIGHT = unit([-0.4, 0.55, 0.75]);
  var TOKENS = { light: { ink: '#121314', bg: '#ffffff' }, dark: { ink: '#e8eaed', bg: '#121314' } };
  var MONO = .6, ASC = 1.02, DSC = .32;          // (JetBrains Mono: its advance and its ascent and descent, per em: a word's box)
  var TAG_TEXT = 13;          // (a wire tag's words start a character's width past its 7-unit colour square, as the schematic's do; 12 Dec, the lane's checker: the square covered the id's first letter, 'W6' read as '■6')
  var PICS = new Map();          // (the parts' pictures, per solid, view, scale and ink)

  function tokens(theme, print) {          // (the page's own ink, so the outlines read in light and dark; on white for print)
    if (print) return TOKENS.light;
    var cs = getComputedStyle(document.documentElement), ink = cs.getPropertyValue('--ink').trim(), bg = cs.getPropertyValue('--bg').trim();
    return { ink: ink || TOKENS[theme].ink, bg: bg || TOKENS[theme].bg };
  }

  // ---------------- one component: the view its exits show best, its picture, where its terminals are on it ----------------
  function meshOf(c) {
    var m = window.BoardViewer && BoardViewer.partMesh && c.part ? BoardViewer.partMesh(c.part) : null;
    if (m && m.nt) return m;
    if (!c.box) return null;          // (no solid in the page: the solve's box stands for it)
    return boxMesh(c.box, '#9aa0a6');
  }
  function boxMesh(box, color) {
    var lo = box[0], hi = box[1], V = [], F = [], k = function (i) { return [(i & 1 ? hi : lo)[0], (i & 2 ? hi : lo)[1], (i & 4 ? hi : lo)[2]]; };
    [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]].forEach(function (q) { var o = V.length / 3; q.forEach(function (i) { V.push.apply(V, k(i)); }); F.push(o, o + 1, o + 2, o, o + 2, o + 3); });
    return { pos: new Float32Array(V), idx: new Uint16Array(F), nt: F.length / 3, color: color, box: true };
  }
  function basisOf(v) {          // screen right r and up u for a view toward v (r x u = v): the world's up stays up, unless the view looks down or up
    var r, u;
    if (Math.abs(v[1]) > .9) { r = unit(sub([1, 0, 0], scl(v, v[0]))); u = cross(v, r); }
    else { u = unit(sub([0, 1, 0], scl(v, v[1]))); r = cross(u, v); }
    return { r: r, u: u, v: v };
  }
  function sizePx(D) { return Math.max(76, Math.min(230, 28 * Math.pow(D, .45))); }          // (a part's largest side: 76 to 230 px, growing with its real size)
  function boost(s, sep, D) { return sep > 1e-3 && sep * s < NEED ? Math.min(Math.max(s, NEED / sep), Math.max(s, MAXPX / D)) : s; }
  function views(c, mesh) {          // every view a part may be drawn from: its basis, its size and scale, how far apart it shows the terminals
    var T = c.terminals.filter(function (t) { return t.at; }), pos = mesh.pos;
    return AXES.map(function (v) { return [v, 0]; }).concat(OBLIQUE.map(function (v) { return [v, v[0] && v[1] && v[2] ? 2 : 1]; })).map(function (a) {
      var B = basisOf(a[0]), x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity, z0 = Infinity, z1 = -Infinity, i, j;
      for (i = 0; i < pos.length; i += 3) {
        var x = pos[i] * B.r[0] + pos[i + 1] * B.r[1] + pos[i + 2] * B.r[2], y = pos[i] * B.u[0] + pos[i + 1] * B.u[1] + pos[i + 2] * B.u[2], z = pos[i] * B.v[0] + pos[i + 1] * B.v[1] + pos[i + 2] * B.v[2];
        if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; if (z < z0) z0 = z; if (z > z1) z1 = z;
      }
      var P = T.map(function (t) { var x = dot(t.at, B.r), y = dot(t.at, B.u); x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); return [x, y]; });
      var D = Math.max(1, x1 - x0, y1 - y0), s = sizePx(D) / D, sep = Infinity, spread = 0;
      for (i = 0; i < P.length; i++) for (j = i + 1; j < P.length; j++) { var d = Math.hypot(P[i][0] - P[j][0], P[i][1] - P[j][1]); sep = Math.min(sep, d); spread += Math.min(1, d / 4); }
      return { B: B, tilt: a[1], D: D, s: s, sep: sep, sepPx: sep * boost(s, sep, D), spread: spread, area: (x1 - x0) * (y1 - y0), z0: z0, z1: z1 };
    });
  }
  function chooseView(c, mesh) {          // the view that shows the exits in the drawing's plane, on the near side, and never two terminals on one spot
    var T = c.terminals.filter(function (t) { return t.at; }), V = views(c, mesh), maxA = Math.max.apply(null, V.map(function (x) { return x.area; })) || 1;
    var pool = V.filter(function (x) { return !x.tilt && x.sepPx >= NEED - 1e-6; });          // (an axis view whose terminals stand apart)
    if (!pool.length) pool = V.filter(function (x) { return x.sepPx >= NEED - 1e-6; });          // (else a 3/4 view)
    if (!pool.length) { var most = Math.max.apply(null, V.map(function (x) { return x.sepPx; })); pool = V.filter(function (x) { return x.sepPx >= most - 1e-6; }); }          // (else the one that sets them furthest apart)
    var best = null;
    pool.forEach(function (x, n) {
      var v = x.B.v, s = 0, near = 0;
      T.forEach(function (t) {
        var dv = t.dir ? dot(t.dir, v) : 0;
        s += t.dir ? 2 * (1 - Math.abs(dv)) + (dv > .5 ? .6 : 0) - (dv < -.5 ? 1.5 : 0) : 0;
        near += .4 * (dot(t.at, v) - x.z0) / Math.max(1e-6, x.z1 - x.z0);
      });
      var score = s + near + .5 * x.spread / Math.max(1, T.length) + .35 * x.area / maxA - .6 * x.tilt - n * 1e-3;
      if (!best || score > best.score) best = { score: score, x: x };
    });
    return best.x;
  }
  function rot(x, y, k) { return k === 1 ? [-y, x] : k === 2 ? [-x, -y] : k === 3 ? [y, -x] : [x, y]; }          // (screen quarter turns, clockwise)
  function frameOf(c, mesh, want) {          // the drawing's frame: its view, its quarter turn (exits toward what they meet), its scale, its size on the page
    var X = chooseView(c, mesh), B = X.B, pos = mesh.pos;
    var exits = c.terminals.map(function (t) { if (!t.dir) return null; var x = dot(t.dir, B.r), y = -dot(t.dir, B.u); return Math.hypot(x, y) > .3 ? [x, y] : null; });
    var bestK = 0, bestS = -Infinity;
    for (var k = 0; k < 4; k++) {
      var s = 0; c.terminals.forEach(function (t, i) { var e = exits[i], w = want[t.id]; if (e && w) { var q = rot(e[0], e[1], k); s += q[0] * w[0] + q[1] * w[1]; } });
      if (s > bestS + 1e-6) { bestS = s; bestK = k; }
    }
    var lo = [Infinity, Infinity], hi = [-Infinity, -Infinity], slo = [Infinity, Infinity], shi = [-Infinity, -Infinity];
    function grow(p, solid) { var q = rot(dot(p, B.r), -dot(p, B.u), bestK); lo[0] = Math.min(lo[0], q[0]); lo[1] = Math.min(lo[1], q[1]); hi[0] = Math.max(hi[0], q[0]); hi[1] = Math.max(hi[1], q[1]); if (solid) { slo[0] = Math.min(slo[0], q[0]); slo[1] = Math.min(slo[1], q[1]); shi[0] = Math.max(shi[0], q[0]); shi[1] = Math.max(shi[1], q[1]); } }
    for (var i = 0; i < pos.length; i += 3) grow([pos[i], pos[i + 1], pos[i + 2]], true);
    c.terminals.forEach(function (t) { if (t.at) grow(t.at, false); });
    var mmW = Math.max(1, hi[0] - lo[0]), mmH = Math.max(1, hi[1] - lo[1]), D = Math.max(mmW, mmH);
    var s2 = boost(sizePx(D) / D, X.sep, D);          // (a part whose terminals sit close is drawn larger, so each one reads)
    return {
      B: B, k: bestK, s: s2, mmW: mmW, mmH: mmH, w: mmW * s2, h: mmH * s2, lo: lo,
      solid: [(slo[0] - lo[0]) * s2, (slo[1] - lo[1]) * s2, (shi[0] - lo[0]) * s2, (shi[1] - lo[1]) * s2],          // (the solid's own extent in the frame, px)
      at: function (p) { var q = rot(dot(p, B.r), -dot(p, B.u), bestK); return [(q[0] - lo[0]) * s2, (q[1] - lo[1]) * s2]; },
      dir: function (d) { if (!d) return null; var q = rot(dot(d, B.r), -dot(d, B.u), bestK), l = Math.hypot(q[0], q[1]); return l > .3 ? [q[0] / l, q[1] / l] : null; },
      toward: function (d) { return d ? dot(d, B.v) : 0; }
    };
  }
  function meshKey(c, mesh) {          // (the solid itself: its id, its size and a sum of its points, so a changed solid gets a new picture)
    var h = 0, p = mesh.pos; for (var i = 0; i < p.length; i += 7) h = (h + p[i] * (1 + i % 13)) % 1e9;
    return (c.part || c.id) + ':' + mesh.nt + ':' + p.length + ':' + h.toFixed(2) + ':' + mesh.color;
  }
  function picture(mesh, F, T, key) {          // the component flat-shaded from its triangles, far ones first, its outline in the page's ink, its creases (a PNG)
    var ck = key + '|' + F.B.v.map(function (x) { return x.toFixed(4); }).join(',') + '|' + F.k + '|' + F.s.toFixed(5) + '|' + T.ink;
    if (PICS.has(ck)) return PICS.get(ck);
    var pad = 4, W = Math.ceil((F.w + 2 * pad) * Q), H = Math.ceil((F.h + 2 * pad) * Q);
    var cnv = document.createElement('canvas'); cnv.width = Math.max(2, Math.min(1400, W)); cnv.height = Math.max(2, Math.min(1400, H));
    var g = cnv.getContext('2d', { willReadFrequently: true }), sc = Math.min(cnv.width / W, cnv.height / H) * Q; if (!g) return null;          // (drawn on the CPU: many small paths, then read back once)
    var pos = mesh.pos, idx = mesh.idx, n = mesh.nt, base = hexRGB(mesh.color), nv = pos.length / 3, P = new Float32Array(2 * nv), Z = new Float32Array(nv), tris = [], i;
    for (i = 0; i < nv; i++) { var p = [pos[3 * i], pos[3 * i + 1], pos[3 * i + 2]], q = F.at(p); P[2 * i] = (q[0] + pad) * sc; P[2 * i + 1] = (q[1] + pad) * sc; Z[i] = dot(p, F.B.v); }
    var key3 = function (a) { return Math.round(pos[3 * a] * 50) + ',' + Math.round(pos[3 * a + 1] * 50) + ',' + Math.round(pos[3 * a + 2] * 50); };
    var edges = new Map();
    for (var t = 0; t < n; t++) {
      var a = idx[3 * t], b = idx[3 * t + 1], c = idx[3 * t + 2];
      var A = [pos[3 * a], pos[3 * a + 1], pos[3 * a + 2]], nn = cross(sub([pos[3 * b], pos[3 * b + 1], pos[3 * b + 2]], A), sub([pos[3 * c], pos[3 * c + 1], pos[3 * c + 2]], A)), l = Math.hypot(nn[0], nn[1], nn[2]);
      if (l < 1e-9) continue;
      nn = [nn[0] / l, nn[1] / l, nn[2] / l];
      if ((P[2 * b] - P[2 * a]) * (P[2 * c + 1] - P[2 * a + 1]) - (P[2 * b + 1] - P[2 * a + 1]) * (P[2 * c] - P[2 * a]) < 0) { var sw = b; b = c; c = sw; }          // (every face wound one way on the page: their union fills)
      var vn = [dot(nn, F.B.r), dot(nn, F.B.u), dot(nn, F.B.v)]; if (vn[2] < 0) vn = [-vn[0], -vn[1], -vn[2]];
      var lit = Math.round(40 * (.4 + .6 * Math.max(0, vn[0] * LIGHT[0] + vn[1] * LIGHT[1] + vn[2] * LIGHT[2]))) / 40;
      var tri = { v: [a, b, c], z: (Z[a] + Z[b] + Z[c]) / 3, n: nn, creases: [], col: 'rgb(' + base.map(function (x) { return Math.round(Math.min(255, x * lit + 18 * lit)); }).join(',') + ')' };
      tris.push(tri);
      [[a, b], [b, c], [c, a]].forEach(function (e) {
        var ka = key3(e[0]), kb = key3(e[1]); if (ka === kb) return;
        var k = ka < kb ? ka + '|' + kb : kb + '|' + ka, list = edges.get(k); if (!list) edges.set(k, list = []);
        list.push({ tri: tri, e: e });
      });
    }
    edges.forEach(function (list) {          // (a crease: two faces meeting at more than 35°; an open edge: a face's border)
      if (list.length === 1) { list[0].tri.creases.push(list[0].e); return; }
      if (list.length === 2 && Math.abs(dot(list[0].tri.n, list[1].tri.n)) < .82) { list[0].tri.creases.push(list[0].e); list[1].tri.creases.push(list[1].e); }
    });
    tris.sort(function (x, y) { return x.z - y.z; });
    g.lineJoin = 'round'; g.lineCap = 'round';
    function add(tr) { var v = tr.v; g.moveTo(P[2 * v[0]], P[2 * v[0] + 1]); g.lineTo(P[2 * v[1]], P[2 * v[1] + 1]); g.lineTo(P[2 * v[2]], P[2 * v[2] + 1]); g.closePath(); }
    g.beginPath(); tris.forEach(add);          // the outline: every face, as one path, drawn wide in ink under the faces themselves
    g.fillStyle = g.strokeStyle = T.ink; g.lineWidth = 2.6 * Q; g.fill(); g.stroke();
    var run = [];
    function flush() {          // (a run of faces of one shade, far to near: one path, then its creases)
      if (!run.length) return;
      g.beginPath(); run.forEach(add); g.fillStyle = g.strokeStyle = run[0].col; g.lineWidth = .7 * Q; g.fill(); g.stroke();
      var cr = run.filter(function (tr) { return tr.creases.length; });
      if (cr.length) {
        g.beginPath(); cr.forEach(function (tr) { tr.creases.forEach(function (e) { g.moveTo(P[2 * e[0]], P[2 * e[0] + 1]); g.lineTo(P[2 * e[1]], P[2 * e[1] + 1]); }); });
        g.strokeStyle = 'rgba(0,0,0,.45)'; g.lineWidth = .9 * Q; g.stroke();
      }
      run = [];
    }
    tris.forEach(function (tr) { if (run.length && run[0].col !== tr.col) flush(); run.push(tr); });
    flush();
    var pic = null;
    try { pic = { url: cnv.toDataURL('image/png'), x: -pad, y: -pad, w: W / Q, h: H / Q }; } catch (e) { return null; }
    PICS.set(ck, pic); if (PICS.size > 160) PICS.delete(PICS.keys().next().value);
    return pic;
  }
  function hull(pts) {          // (the convex hull of points on the page: a mated half's outline)
    pts = pts.slice().sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; });
    function half(list) { var h = []; list.forEach(function (p) { while (h.length >= 2 && (h[h.length - 1][0] - h[h.length - 2][0]) * (p[1] - h[h.length - 2][1]) - (h[h.length - 1][1] - h[h.length - 2][1]) * (p[0] - h[h.length - 2][0]) <= 0) h.pop(); h.push(p); }); return h; }
    var a = half(pts), b = half(pts.slice().reverse()); a.pop(); b.pop(); return a.concat(b);
  }

  // ---------------- the words: each where it covers no other word, no pad and no wire's first stretch ----------------
  function textBox(cx, cy, w, h) { return { x: cx - w / 2, y: cy - h / 2, w: w, h: h }; }
  function overlap(a, b, m) { return a.x < b.x + b.w + m && b.x < a.x + a.w + m && a.y < b.y + b.h + m && b.y < a.y + a.h + m; }
  function Room(xMin, yMin) { this.words = []; this.marks = []; this.parts = []; this.xMin = xMin; this.yMin = yMin; }
  Room.prototype.fits = function (b) {          // (on no word, no pad and no wire's first stretch, inside the drawing's top and left)
    if (b.x < this.xMin || b.y < this.yMin) return false;
    for (var i = 0; i < this.words.length; i++) if (overlap(b, this.words[i], .5)) return false;
    for (i = 0; i < this.marks.length; i++) if (overlap(b, this.marks[i], 0)) return false;
    return true;
  };
  Room.prototype.onPart = function (b) { for (var i = 0; i < this.parts.length; i++) if (overlap(b, this.parts[i], 0)) return true; return false; };
  function leaderTo(b, x, y) {          // (from the word's box to its point: the box's nearest edge)
    var qx = Math.max(b.x, Math.min(b.x + b.w, x)), qy = Math.max(b.y, Math.min(b.y + b.h, y));
    return Math.hypot(qx - x, qy - y) < 3 ? null : 'M' + f(qx) + ' ' + f(qy) + 'L' + f(x) + ' ' + f(y);
  }
  function aroundSpots(x, y, w, h, away) {          // (further out around a point, on a leader: the side away from its wire first)
    var out = [], ang = away ? Math.atan2(away[1], away[0]) : 0;
    [30, 44, 60, 80, 104].forEach(function (r) {
      for (var j = 0; j < 16; j++) {
        var th = ang + (j % 2 ? 1 : -1) * Math.ceil(j / 2) * Math.PI / 8;
        out.push([x + Math.cos(th) * (r + w / 2 - 10), y + Math.sin(th) * (r * .7 + h / 2)]);
      }
    });
    return out;
  }
  function termSpots(pin, w, h) {          // a terminal's name, best first: inside its part against its exit, stacked beside that, beside its wire, round its pad
    var out = [], x = pin.x, y = pin.y, e = pin.e, G = 6;
    if (e) {
      var nx = -e[1], ny = e[0], ae = Math.abs(e[0]) * w + Math.abs(e[1]) * h, an = Math.abs(nx) * w + Math.abs(ny) * h;
      var ix = x - e[0] * (G + ae / 2), iy = y - e[1] * (G + ae / 2);
      [0, 1, -1, 2, -2, 3, -3].forEach(function (j) { out.push([ix + nx * j * (an + 1), iy + ny * j * (an + 1)]); });
      var ox = x + e[0] * (G + 4 + ae / 2), oy = y + e[1] * (G + 4 + ae / 2);
      [1, -1, 2, -2].forEach(function (j) { var d = (Math.abs(j) - 1) * (an + 1) + an / 2 + 6; out.push([ox + nx * (j > 0 ? d : -d), oy + ny * (j > 0 ? d : -d)]); });
    } else {
      [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, 1], [1, -1], [-1, -1]].forEach(function (d) { out.push([x + d[0] * (7 + w / 2), y + d[1] * (7 + h / 2)]); });
    }
    return out;
  }

  // ---------------- the whole drawing ----------------
  function markup(m, opts) {
    opts = opts || {};
    var theme = opts.theme === 'dark' ? 'dark' : 'light', T = tokens(theme, opts.print);
    if (!m || !m.components || !m.components.some(function (c) { return c.terminals.some(function (t) { return t.at; }); }))
      return { svg: '', why: 'This page\'s wiring model has no terminal places: the realistic drawing shows once the page is built again.' };
    var L = (opts.layoutOf || (window.BoardWiring && BoardWiring.layoutOf))(m), col = new Map(), row = new Map();
    L.cols.forEach(function (ids, k) { ids.forEach(function (id, i) { col.set(id, k); row.set(id, i); }); });
    // where each terminal's wire should head: toward the column of what it meets (the same column: up or down)
    var want = new Map(m.components.map(function (c) { return [c.id, {}]; }));
    function aim(a, b) {
      var ka = col.get(a.c), kb = col.get(b.c), w = want.get(a.c); if (!w || a.t == null) return;
      w[a.t] = kb > ka ? [1, 0] : kb < ka ? [-1, 0] : row.get(b.c) > row.get(a.c) ? [0, 1] : [0, -1];
    }
    m.wires.forEach(function (w) { aim(w.a, w.b); aim(w.b, w.a); });
    (m.links || []).forEach(function (l) { aim(l.a, { c: l.b.c }); });
    var parts = new Map();
    m.components.forEach(function (c) {
      var mesh = meshOf(c); if (!mesh) return;
      var F = frameOf(c, mesh, want.get(c.id) || {});
      parts.set(c.id, { c: c, mesh: mesh, F: F, pic: picture(mesh, F, T, meshKey(c, mesh)) });
    });
    // columns: each part centred in its column, near the height of what it meets in the schematic, never on another
    var colW = L.cols.map(function (ids) { return Math.max.apply(null, [140].concat(ids.filter(function (id) { return parts.has(id); }).map(function (id) { var P = parts.get(id); return Math.max(P.F.w, labelW(P.c)); }))); });
    var colX = [LEFT]; colW.forEach(function (w, k) { colX.push(colX[k] + w + GAPX); });
    var meanS = 0, meanR = 0, nS = 0; L.boxes.forEach(function (b, id) { if (parts.has(id)) { meanS += b.h; meanR += parts.get(id).F.h + GAPY; nS++; } });
    var K = nS ? meanR / Math.max(1, meanS) : 1;
    L.cols.forEach(function (ids, k) {
      var y = -Infinity;
      ids.filter(function (id) { return parts.has(id); }).map(function (id) { var b = L.boxes.get(id); return { id: id, want: (b.y + b.h / 2) * K }; })
        .sort(function (a, b) { return a.want - b.want; }).forEach(function (it) {
          var P = parts.get(it.id), top = Math.max(it.want - P.F.h / 2, y);
          P.x = colX[k] + (colW[k] - P.F.w) / 2; P.y = top; y = top + P.F.h + GAPY;
        });
    });
    var minY = Infinity; parts.forEach(function (P) { minY = Math.min(minY, P.y); });
    parts.forEach(function (P) { P.y += TOP - minY; });
    // each terminal on the page: its pad, the way its wire leaves, whether it is on the part's solid or past it (on the solve's box: a mated half)
    var pins = new Map();
    parts.forEach(function (P, id) {
      var F = P.F, S = F.solid, off = [];
      P.c.terminals.forEach(function (t) {
        if (!t.at) return;
        var q = F.at(t.at), pin = { x: P.x + q[0], y: P.y + q[1], e: F.dir(t.dir), z: F.toward(t.dir), t: t, P: P };
        if (q[0] < S[0] - 4.5 || q[1] < S[1] - 4.5 || q[0] > S[2] + 4.5 || q[1] > S[3] + 4.5) off.push(pin);
        pins.set(id + '\u0000' + t.id, pin);
      });
      if (!off.length || P.mesh.box) return;
      if (P.c.box) P.mate = hull(boxMesh(P.c.box).pos.reduce(function (a, v, i, arr) { if (i % 3 === 0) { var q = F.at([arr[i], arr[i + 1], arr[i + 2]]); a.push([P.x + q[0], P.y + q[1]]); } return a; }, []));
      var mb = P.mate && P.mate.reduce(function (b, q) { return [Math.min(b[0], q[0]), Math.min(b[1], q[1]), Math.max(b[2], q[0]), Math.max(b[3], q[1])]; }, [Infinity, Infinity, -Infinity, -Infinity]);
      P.stubs = off.filter(function (p) { return !mb || p.x < mb[0] - 4.5 || p.y < mb[1] - 4.5 || p.x > mb[2] + 4.5 || p.y > mb[3] + 4.5; }).map(function (p) {          // (a terminal past its solid and any box: a lead from the solid's edge to it)
        return [Math.max(P.x + S[0], Math.min(P.x + S[2], p.x)), Math.max(P.y + S[1], Math.min(P.y + S[3], p.y)), p.x, p.y];
      });
    });
    function pinAt(c, t) { return pins.get(c + '\u0000' + t) || null; }
    function centre(c) { var P = parts.get(c); return P ? { x: P.x + P.F.w / 2, y: P.y + P.F.h / 2 } : null; }
    // the wires' curves: from each real exit, leaving the way it leaves, to the other
    var wires = [];
    m.wires.forEach(function (w) {
      var A = pinAt(w.a.c, w.a.t), B = pinAt(w.b.c, w.b.t); if (!A || !B) return;
      var ea = A.e || unit2(B.x - A.x, B.y - A.y), eb = B.e || unit2(A.x - B.x, A.y - B.y), wd = Math.max(1.8, Math.min(6, (+w.odMm || 2) * 1.1));
      var dist = Math.hypot(B.x - A.x, B.y - A.y), k = Math.max(34, Math.min(240, dist * .45)), st = 10 + wd;
      var a1 = [A.x + ea[0] * st, A.y + ea[1] * st], b1 = [B.x + eb[0] * st, B.y + eb[1] * st];
      var c1 = [a1[0] + ea[0] * k, a1[1] + ea[1] * k], c2 = [b1[0] + eb[0] * k, b1[1] + eb[1] * k];
      wires.push({ w: w, A: A, B: B, wd: wd, a1: a1, b1: b1, c1: c1, c2: c2,
        d: 'M' + f(A.x) + ' ' + f(A.y) + 'L' + f(a1[0]) + ' ' + f(a1[1]) + 'C' + f(c1[0]) + ' ' + f(c1[1]) + ' ' + f(c2[0]) + ' ' + f(c2[1]) + ' ' + f(b1[0]) + ' ' + f(b1[1]) + 'L' + f(B.x) + ' ' + f(B.y),
        lab: w.id + ' · ' + String(w.gauge || '').replace(/\s*x\s*/, '×').replace(/\s*AWG$/i, '') + ' · ' + (w.lead ? 'lead' : w.cutMm == null ? '?' : Math.round(w.cutMm)) });
    });
    // the room the words share: the heading, each part's name and size, every pad, every wire's first stretch at its terminal
    var room = new Room(2, 2), title = 'REALISTIC WIRING · ' + String(m.name || '').toUpperCase();
    var notes = ['Each part as its CAD model shows it, seen from the side its wires leave; its terminals where they are on it. Each wire in its insulation colour, as thick as it is.',
      'A wire: its id · gauge (AWG) · cut length (mm). Parts are not to one scale: each one\'s size is under its name. From the wiring solve ' + (m.key || '') + '.'];
    room.words.push({ x: LEFT, y: 8, w: title.length * 12.6, h: 25 }, { x: LEFT, y: 35, w: notes[0].length * 6, h: 13.5 }, { x: LEFT, y: 50, w: notes[1].length * 6, h: 13.5 });
    parts.forEach(function (P) {
      room.words.push({ x: P.x - 2, y: P.y - 30, w: labelW(P.c) + 4, h: 27 });          // (its name and its size)
      room.parts.push({ x: P.x - 4, y: P.y - 4, w: P.F.w + 8, h: P.F.h + 8 });
    });
    pins.forEach(function (p) { p.mark = { x: p.x - 4.5, y: p.y - 4.5, w: 9, h: 9 }; room.marks.push(p.mark); });
    wires.forEach(function (W) {
      [[W.A, W.a1], [W.B, W.b1]].forEach(function (s) { var r = W.wd / 2 + 1; room.marks.push({ x: Math.min(s[0].x, s[1][0]) - r, y: Math.min(s[0].y, s[1][1]) - r, w: Math.abs(s[0].x - s[1][0]) + 2 * r, h: Math.abs(s[0].y - s[1][1]) + 2 * r }); });
    });
    // the terminals' names: the most crowded terminals first, so they keep the places nearest their pads
    var tlabs = [], order = Array.from(pins.values());
    order.forEach(function (p) { p.crowd = order.filter(function (q) { return q !== p && Math.hypot(q.x - p.x, q.y - p.y) < 40; }).length; });
    order.sort(function (a, b) { return b.crowd - a.crowd; });
    order.forEach(function (p) {
      var full = trunc(short(p.t.label) || p.t.id, 20), id = trunc(p.t.id, 8), got = null;
      [full, id].some(function (text) {
        var w = text.length * 4.8 + 6, h = 10.8;
        return termSpots(p, w, h).some(function (s) { var b = textBox(s[0], s[1], w, h); if (room.fits(b)) { got = { text: text, b: b, lead: null }; return true; } return false; });
      });
      if (!got) {          // (no room near its pad: further out, on a thin leader to it)
        var text = full.length > 12 ? id : full, w = text.length * 4.8 + 6, h = 10.8;
        aroundSpots(p.x, p.y, w, h, p.e ? [-p.e[0], -p.e[1]] : null).some(function (s) { var b = textBox(s[0], s[1], w, h); if (room.fits(b)) { got = { text: text, b: b, lead: leaderTo(b, p.x, p.y) }; return true; } return false; });
        if (!got) { var b = textBox(p.x + 7 + w / 2, p.y, w, h); got = { text: text, b: b, lead: null }; }
      }
      room.words.push(got.b);
      tlabs.push({ p: p, text: got.text, b: got.b, lead: got.lead });
    });
    // the wires' tags: on the curve where it covers no word and no part, else on it over a part, else beside it or further out on a leader
    var wtags = [];
    wires.forEach(function (W) {
      var w = W.lab.length * 5.7 + 19, h = 13, p4 = [W.a1, W.c1, W.c2, W.b1], got = null, over = null;          // (its colour square, a character's room, its words: TAG_TEXT)
      [.5, .38, .62, .28, .72, .2, .8, .44, .56, .33, .67, .14, .86].some(function (t) {
        var q = bez(p4, t), b = textBox(q[0], q[1], w, h);
        if (!room.fits(b)) return false;
        if (!room.onPart(b)) { got = { b: b, lead: null }; return true; }
        if (!over) over = { b: b, lead: null };
        return false;
      });
      if (!got) [.5, .38, .62, .28, .72, .2, .8].some(function (t) {
        var q = bez(p4, t), d = bezD(p4, t), l = Math.hypot(d[0], d[1]) || 1, nx = -d[1] / l, ny = d[0] / l;
        return [1, -1].some(function (sg) {
          var off = (Math.abs(nx) * w + Math.abs(ny) * h) / 2 + 7, b = textBox(q[0] + nx * sg * off, q[1] + ny * sg * off, w, h);
          if (room.fits(b) && !room.onPart(b)) { got = { b: b, lead: leaderTo(b, q[0], q[1]) }; return true; }
          return false;
        });
      });
      if (!got) got = over;
      if (!got) { var q = bez(p4, .5); aroundSpots(q[0], q[1], w, h, null).some(function (s) { var b = textBox(s[0], s[1], w, h); if (room.fits(b)) { got = { b: b, lead: leaderTo(b, q[0], q[1]) }; return true; } return false; }); }
      if (!got) { var q2 = bez(p4, .5); got = { b: textBox(q2[0], q2[1], w, h), lead: null }; }
      room.words.push(got.b);
      wtags.push({ W: W, b: got.b, lead: got.lead });
    });
    // the drawing's size: every part and every word in it
    var Wd = colX[colX.length - 1] - GAPX + LEFT, H = 0;
    parts.forEach(function (P) { H = Math.max(H, P.y + P.F.h + 36); });
    tlabs.concat(wtags).forEach(function (l) { Wd = Math.max(Wd, l.b.x + l.b.w + LEFT); H = Math.max(H, l.b.y + l.b.h + 24); });
    var o = [];
    o.push('<svg xmlns="http://www.w3.org/2000/svg" class="ew-svg ew-real-svg" viewBox="0 0 ' + Wd.toFixed(1) + ' ' + H.toFixed(1) + '" data-w="' + Wd.toFixed(1) + '" data-h="' + H.toFixed(1) + '" data-dh="' + H.toFixed(1) +
      '" role="img" aria-label="' + esc('Realistic wiring drawing: ' + parts.size + ' parts, ' + m.wires.length + ' wires') + '">');
    o.push('<text class="ttl" x="' + LEFT + '" y="26" font-size="17">' + esc(title) + '</text>');
    o.push('<text class="mu" x="' + LEFT + '" y="46" font-size="10">' + esc(notes[0]) + '</text>');
    o.push('<text class="mu" x="' + LEFT + '" y="61" font-size="10">' + esc(notes[1]) + '</text>');
    // the parts
    o.push('<g class="ew-comps">');
    parts.forEach(function (P, id) {
      var c = P.c, F = P.F, x = P.x, y = P.y;
      var frame = { r: F.B.r, u: F.B.u, v: F.B.v, k: F.k, s: +F.s.toFixed(5), x: +x.toFixed(2), y: +y.toFixed(2), lo: F.lo.map(function (q) { return +q.toFixed(3); }) };          // (page = (x, y) + (turn(p.r, -p.u) - lo) * s: a check reads it back)
      o.push('<g class="ew-c ew-rc" data-comp="' + esc(id) + '" data-frame="' + esc(JSON.stringify(frame)) + '"' + (P.mesh.box ? ' data-box="1"' : '') + '><title>' + esc(c.label + ': ' + c.name) + '</title>' +
        '<rect class="hit" x="' + (x - 6).toFixed(1) + '" y="' + (y - 30).toFixed(1) + '" width="' + (Math.max(F.w, labelW(c)) + 12).toFixed(1) + '" height="' + (F.h + 36).toFixed(1) + '"/>' +
        '<rect class="frame" x="' + (x - 4).toFixed(1) + '" y="' + (y - 4).toFixed(1) + '" width="' + (F.w + 8).toFixed(1) + '" height="' + (F.h + 8).toFixed(1) + '" rx="2"/>');
      if (P.mate) o.push('<polygon class="mate" points="' + P.mate.map(function (q) { return f(q[0]) + ',' + f(q[1]); }).join(' ') + '" fill="' + esc(P.mesh.color) + '"><title>' + esc(c.label + ': the rest of it as the wiring solve\'s box has it (its solid in the model is one half); its far terminals are on it') + '</title></polygon>');
      (P.stubs || []).forEach(function (q) { o.push('<path class="stub" d="M' + f(q[0]) + ' ' + f(q[1]) + 'L' + f(q[2]) + ' ' + f(q[3]) + '"/>'); });
      if (P.pic) o.push('<image href="' + P.pic.url + '" x="' + (x + P.pic.x).toFixed(1) + '" y="' + (y + P.pic.y).toFixed(1) + '" width="' + P.pic.w.toFixed(1) + '" height="' + P.pic.h.toFixed(1) + '" preserveAspectRatio="none"/>');
      else o.push('<rect class="box" x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + F.w.toFixed(1) + '" height="' + F.h.toFixed(1) + '" rx="2"/>');
      c.terminals.forEach(function (t) {
        var p = pinAt(id, t.id); if (!p) return;
        var e = p.e, z = p.z, px = p.x, py = p.y;
        o.push('<g class="term' + (t.wired ? '' : ' off') + '" data-term="' + esc(t.id) + '" data-at="' + px.toFixed(2) + ',' + py.toFixed(2) + '"' + (e ? ' data-exit="' + e[0].toFixed(3) + ',' + e[1].toFixed(3) + '"' : ' data-toward="' + (z > 0 ? 1 : -1) + '"') + '><title>' + esc(c.label + ' ' + t.label + (t.wired ? '' : ' (not used)') + (z > .5 ? ' · its wire comes toward you' : z < -.5 ? ' · its wire leaves away from you' : '')) + '</title>' +
          (z > .5 ? '<circle class="pad" cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="4"/><circle class="dotc" cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="1.4"/>' :
            '<circle class="pad" cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="3.2"/>') + '</g>');
      });
      o.push('</g>');
    });
    o.push('</g>');
    // the wires, over the parts
    o.push('<g class="ew-wires">');
    wires.forEach(function (W) {
      var w = W.w, A = W.A, B = W.B, d = W.d;
      o.push('<g class="ew-w ew-rw" data-wire="' + esc(w.id) + '"><title>' + esc(wireTitle(w, A, B)) + '</title>' +
        '<path class="hit" d="' + d + '"/><path class="wo" d="' + d + '" stroke-width="' + (W.wd + 2.4).toFixed(1) + '"/><path class="wc" d="' + d + '" stroke="' + esc(w.hex) + '" stroke-width="' + W.wd.toFixed(1) + '"/>' +
        endMark(A, w.a, w.hex) + endMark(B, w.b, w.hex) + '</g>');
    });
    (m.links || []).forEach(function (l, i) {          // (a part plugged into another's terminal, no wire)
      var A = pinAt(l.a.c, l.a.t), B = centre(l.b.c); if (!A || !B) return;
      o.push('<g class="ew-l" data-link="link' + i + '"><title>' + esc(A.P.c.label + ' ' + short(A.t.label) + ': ' + ((parts.get(l.b.c) || {}).c || {}).label + ' plugs into it (no wire)') + '</title><path class="link" d="M' + f(A.x) + ' ' + f(A.y) + 'L' + f(B.x) + ' ' + f(B.y) + '"/></g>');
    });
    o.push('</g>');
    // the words, over everything: the parts' names and sizes (12 Dec, the lane's checker: the wires were drawn over them), the terminals' names, then the
    // wires' tags (each a pick, as its part or wire)
    o.push('<g class="ew-tags">');
    parts.forEach(function (P, id) {
      var c = P.c, F = P.F, x = P.x, y = P.y;
      o.push('<g class="nm" data-comp="' + esc(id) + '"><title>' + esc(c.label + ': ' + c.name) + '</title>' +
        '<text class="ttl" x="' + x.toFixed(1) + '" y="' + (y - 18).toFixed(1) + '" font-size="10.5">' + esc(trunc(c.label.toUpperCase(), 22)) + (c.rating ? ' <tspan class="tx em">' + esc(c.rating) + '</tspan>' : '') + '</text>' +
        '<text class="mu" x="' + x.toFixed(1) + '" y="' + (y - 6).toFixed(1) + '" font-size="8">' + esc(Math.round(F.mmW) + ' × ' + Math.round(F.mmH) + ' mm' + (P.mesh.box ? ' · its box (no solid)' : '')) + '</text></g>');
    });
    tlabs.forEach(function (l) {
      var p = l.p, t = p.t, b = l.b, cx = b.x + b.w / 2;
      o.push('<g class="tl' + (t.wired ? '' : ' off') + '" data-comp="' + esc(p.P.c.id) + '" data-term="' + esc(t.id) + '"><title>' + esc(p.P.c.label + ' ' + t.label + (t.wired ? '' : ' (not used)')) + '</title>' +
        (l.lead ? '<path class="ld" d="' + l.lead + '"/>' : '') + '<rect class="tbg" x="' + f(b.x) + '" y="' + f(b.y) + '" width="' + f(b.w) + '" height="' + f(b.h) + '" rx="1.5"/>' +
        '<text class="' + (t.wired ? 'tx em' : 'off') + '" x="' + f(cx) + '" y="' + f(b.y + b.h / 2 + 2.9) + '" font-size="8" text-anchor="middle">' + esc(l.text) + '</text></g>');
    });
    wtags.forEach(function (l) {
      var w = l.W.w, b = l.b;
      o.push('<g class="lab" data-wire="' + esc(w.id) + '"><title>' + esc(wireTitle(w, l.W.A, l.W.B)) + '</title>' + (l.lead ? '<path class="ld" d="' + l.lead + '"/>' : '') +
        '<rect class="bg" x="' + f(b.x) + '" y="' + f(b.y) + '" width="' + f(b.w) + '" height="' + f(b.h) + '" rx="1.5"/><rect class="sw" x="' + f(b.x + 3) + '" y="' + f(b.y + 3) + '" width="7" height="7" fill="' + esc(w.hex) + '"/>' +
        '<text class="tx em" x="' + f(b.x + 3 + TAG_TEXT) + '" y="' + f(b.y + b.h / 2 + 3.4) + '" font-size="9.5">' + esc(l.W.lab) + '</text></g>');
    });
    o.push('</g></svg>');
    return { svg: o.join(''), parts: parts.size, wires: m.wires.length };
  }
  function wireTitle(w, A, B) {
    return w.id + ': ' + A.P.c.label + ' ' + short(w.a.label) + ' to ' + B.P.c.label + ' ' + short(w.b.label) + '. ' +
      [w.gauge, w.colour, w.lead ? 'factory lead' : w.cutMm != null ? 'cut ' + Math.round(w.cutMm) + ' mm' : ''].filter(Boolean).join(', ') + '. Ends: ' + (w.a.connector || w.a.joint || 'not stated') + ' / ' + (w.b.connector || w.b.joint || 'not stated') + '.';
  }
  function f(v) { return (+v).toFixed(1); }
  function unit2(x, y) { var l = Math.hypot(x, y) || 1; return [x / l, y / l]; }
  function labelW(c) { return Math.min(22, c.label.length + (c.rating ? c.rating.length + 1 : 0)) * 7.6 + 10; }
  function bez(p, t) { var u = 1 - t; return [u * u * u * p[0][0] + 3 * u * u * t * p[1][0] + 3 * u * t * t * p[2][0] + t * t * t * p[3][0], u * u * u * p[0][1] + 3 * u * u * t * p[1][1] + 3 * u * t * t * p[2][1] + t * t * t * p[3][1]]; }
  function bezD(p, t) { var u = 1 - t; return [0, 1].map(function (i) { return 3 * u * u * (p[1][i] - p[0][i]) + 6 * u * t * (p[2][i] - p[1][i]) + 3 * t * t * (p[3][i] - p[2][i]); }); }
  function endMark(A, e, hex) {          // how the wire ends there: a solder cup or tab (a filled square), a plug (an open box), spliced to a lead (a dot), through (two bars)
    var x = A.x, y = A.y, j = e.joint;
    if (j === 'solder') return '<rect class="end" x="' + f(x - 3.4) + '" y="' + f(y - 3.4) + '" width="6.8" height="6.8" fill="' + esc(hex) + '"/>';
    if (j === 'plug') return '<rect class="end" x="' + f(x - 4) + '" y="' + f(y - 3.4) + '" width="8" height="6.8" fill="var(--bg)"/>';
    if (j === 'splice') return '<circle class="end" cx="' + f(x) + '" cy="' + f(y) + '" r="3.4" fill="' + esc(hex) + '"/>';
    if (j === 'through') return '<path class="end" d="M' + f(x - 2) + ' ' + f(y - 4.5) + 'v9M' + f(x + 2) + ' ' + f(y - 4.5) + 'v9"/>';
    return '';
  }

  // (13 Dec: a click on a part shows, in a small strip at the bottom of the screen, which part it is and its shape seen sideways) one part by itself
  // (BoardViewer.partMesh, in its own frame), seen along its thinnest side with its longest side across, drawn as this drawing draws its parts: the
  // Assembly guide's part panel (review8.js asPart). w, h: the room for it, px
  function side(id, w, h) {
    var mesh = window.BoardViewer && BoardViewer.partMesh ? BoardViewer.partMesh(id, true) : null;
    if (!mesh || !mesh.nt) return null;
    var pos = mesh.pos, lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity], i, d;
    for (i = 0; i < pos.length; i += 3) for (d = 0; d < 3; d++) { lo[d] = Math.min(lo[d], pos[i + d]); hi[d] = Math.max(hi[d], pos[i + d]); }
    var size = [hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]], v = [0, 0, 0]; v[size.indexOf(Math.min.apply(null, size))] = 1;
    var B = basisOf(v), x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (i = 0; i < pos.length; i += 3) { var p = [pos[i], pos[i + 1], pos[i + 2]], x = dot(p, B.r), y = -dot(p, B.u); x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
    var k = y1 - y0 > x1 - x0 ? 1 : 0;          // (taller than wide: a quarter turn)
    var q0 = k ? [-y1, x0] : [x0, y0], mmW = k ? y1 - y0 : x1 - x0, mmH = k ? x1 - x0 : y1 - y0, s = Math.min(w / Math.max(mmW, 1e-6), h / Math.max(mmH, 1e-6));
    var F = { B: B, k: k, s: s, w: mmW * s, h: mmH * s, at: function (pt) { var q = rot(dot(pt, B.r), -dot(pt, B.u), k); return [(q[0] - q0[0]) * s, (q[1] - q0[1]) * s]; } };
    var theme = document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
    return picture(mesh, F, tokens(theme, false), meshKey({ id: id }, mesh));
  }

  window.BoardWiringReal = { markup: markup, side: side };
})();
