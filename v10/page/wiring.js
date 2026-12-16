/* wiring.js - the Assembly guide's Electronics (11 Dec): all the components, how they are wired together and how to wire each part, as a
   proper wiring schematic and a visual explanation, not as mechanical steps.
   Generic: everything is drawn from the electrical model of the guide variant's wiring solve (page/wiring_model.py, story.wiring[key].electrical);
   a guide with no wiring chapter shows no Electronics, and a re-solved harness redraws with no change here.
   - (13 Dec) No mechanical/electronic switch at the top: the
     guide's chapters run in one order and guide the person. The wiring chapter (the one with wiring data) has the schematic and the electrical
     steps; every other chapter keeps its own steps.
   - The section opens on the schematic (SVG in the page): every component with every terminal, every wire with its gauge, colour, cut length
     and the connector at each end, every fuse with its rating; each circuit in its colour; zoom, pan, print. Light and dark from the page's tokens.
   - In 3D the harness in the circuit colours with a legend, the rest in X-ray. A wire or a part picked in the schematic is shown with its
     route in 3D; a wire picked in 3D is picked in the schematic.
   - A wiring step reads as electrical work: terminal to terminal, the wire and how it is made, the tools, its place in the order, the check
     before power, its schematic excerpt and its 3D route.
   review8.js calls BoardWiring.step() at the end of each guide step and draws the 3D through BoardViewer.assemblyScene(). */
(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  var PAL = {
    light: { power: '#c8102e', charge: '#b25e00', phases: '#1f5fd1', feed: '#1b7f45', signal: '#7d3cc8', other: '#6a6e74' },
    dark: { power: '#ff6b6b', charge: '#ffb454', phases: '#79a8ff', feed: '#5fd08f', signal: '#c39bff', other: '#9a9fa6' }
  };
  var KIND_WORDS = { source: 'energy source', fuse: 'fuse', switch: 'switch', controller: 'controller', connector: 'connector', port: 'port',
    display: 'display', button: 'button', receiver: 'receiver', passthrough: 'pass-through', motor: 'motor', converter: 'converter', load: 'load', control: 'control', part: 'part' };
  function kindWord(c) { return c.kind === 'port' && /charg/i.test(c.name) ? 'charge port' : KIND_WORDS[c.kind] || c.kind; }
  var JOINT_WORDS = { solder: 'soldered', splice: 'spliced to its lead', plug: 'plugged in', own: 'its own lead', through: 'passes through', spec: 'see its note' };
  var BW = 140, HEAD = 30, ROW = 16, GAP = 18, EXIT = 10, LANE = 7, ENTRY = 96, TOP = 78, LEFT = 18;
  var E = { ctx: null, key: null, model: null, L: null, svgKey: null, realKey: null, sel: null, stepSel: null, hover: null, mq: window.matchMedia('(max-width:820px)'),
    kind: 'schematic', vs: { schematic: { view: null, mode: 'fit' }, real: { view: null, mode: 'fit' } } };          // (12 Dec) kind: the drawing shown; vs: each drawing's own zoom and pan
  function VS() { return E.vs[E.kind]; }

  function theme() { return document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light'; }
  function hexRGB(h) { return [1, 3, 5].map(function (i) { return parseInt(h.slice(i, i + 2), 16) / 255; }); }
  function comp(m, id) { return m && m.components.find(function (c) { return c.id === id; }); }
  function wire(m, id) { return m && m.wires.find(function (w) { return w.id === id; }); }
  function circ(m, id) { return (m.circuits || []).find(function (c) { return c.id === id; }) || { id: id, kind: 'other', name: 'Other' }; }
  function ckind(m, w) { return circ(m, w.circuit).kind || 'other'; }
  function short(t) { return String(t || '').split(' (')[0].trim(); }
  function endName(m, e) { var c = comp(m, e.c); return (c ? c.label : e.c) + ' ' + short(e.label); }
  function gaugeShort(g) { return String(g || '').replace(/\s*x\s*/, '×'); }
  function mm(v) { return v == null ? '' : Math.round(v) + ' mm'; }
  function fuses(m) { return m.components.filter(function (c) { return c.kind === 'fuse'; }); }

  // ---------------- the schematic's geometry: columns from the energy source outwards, each part a box of its terminals, wires in channels ----------------
  function layoutModel(m) {
    var C = new Map(m.components.map(function (c) { return [c.id, c]; }));
    var W = m.wires.filter(function (w) { return C.has(w.a.c) && C.has(w.b.c); });
    var LK = (m.links || []).filter(function (l) { return C.has(l.a.c) && C.has(l.b.c); });
    var ids = Array.from(C.keys()).sort();
    var edges = W.map(function (w) { return { a: w.a.c, b: w.b.c }; }).concat(LK.map(function (l) { return { a: l.a.c, b: l.b.c }; }));
    var nb = new Map(ids.map(function (k) { return [k, new Set()]; }));
    edges.forEach(function (e) { if (e.a !== e.b) { nb.get(e.a).add(e.b); nb.get(e.b).add(e.a); } });
    var dist = new Map();
    function bfs(seeds) {
      var q = seeds.slice(); seeds.forEach(function (s) { dist.set(s, 0); });
      while (q.length) { var c = q.shift(); Array.from(nb.get(c)).sort().forEach(function (n) { if (!dist.has(n)) { dist.set(n, dist.get(c) + 1); q.push(n); } }); }
    }
    var seeds = (m.sources || []).filter(function (s) { return C.has(s); });
    if (seeds.length) bfs(seeds);
    while (dist.size < ids.length) {
      var rest = ids.filter(function (k) { return !dist.has(k); }).sort(function (a, b) { return nb.get(b).size - nb.get(a).size || (a < b ? -1 : 1); });
      bfs([rest[0]]);
    }
    // each connection runs from the part nearer the source to the farther one (a tie: the wire's own direction); a part's column is its longest path
    var out = new Map(ids.map(function (k) { return [k, new Set()]; })), indeg = new Map(ids.map(function (k) { return [k, 0]; }));
    edges.forEach(function (e) {
      if (e.a === e.b) return;
      var u = e.a, v = e.b; if (dist.get(u) > dist.get(v)) { u = e.b; v = e.a; }
      if (!out.get(u).has(v)) { out.get(u).add(v); indeg.set(v, indeg.get(v) + 1); }
    });
    var layer = new Map(ids.map(function (k) { return [k, 0]; })), q = ids.filter(function (k) { return !indeg.get(k); }), done = 0;
    while (q.length) {
      var u = q.shift(); done++;
      out.get(u).forEach(function (v) { layer.set(v, Math.max(layer.get(v), layer.get(u) + 1)); indeg.set(v, indeg.get(v) - 1); if (!indeg.get(v)) q.push(v); });
    }
    if (done < ids.length) ids.forEach(function (k) { layer.set(k, dist.get(k)); });          // (a loop in the harness: by distance)
    var ncol = Math.max.apply(null, Array.from(layer.values())) + 1;
    var cols = []; for (var k = 0; k < ncol; k++) cols.push(ids.filter(function (i) { return layer.get(i) === k; }));
    // the order in each column: the mean place of what it connects to, before and then after (four sweeps)
    var pos = new Map();
    function setPos() { cols.forEach(function (c) { c.forEach(function (id, i) { pos.set(id, (i + .5) / c.length); }); }); }
    setPos();
    for (var s = 0; s < 4; s++) {
      var down = s % 2 === 0;
      for (var kk = down ? 1 : ncol - 2; down ? kk < ncol : kk >= 0; kk += down ? 1 : -1) {
        (function (k) {
          var key = function (c) {
            var v = Array.from(nb.get(c)).filter(function (n) { return down ? layer.get(n) < k : layer.get(n) > k; }).map(function (n) { return pos.get(n); });
            return v.length ? v.reduce(function (a, b) { return a + b; }, 0) / v.length : pos.get(c);
          };
          var keys = new Map(cols[k].map(function (c) { return [c, key(c)]; }));
          cols[k].sort(function (a, b) { return keys.get(a) - keys.get(b) || (a < b ? -1 : 1); });
          cols[k].forEach(function (id, i) { pos.set(id, (i + .5) / cols[k].length); });
        })(kk);
      }
    }
    // terminals in each box: in the order of what they meet (unwired terminals last)
    var ends = [];          // {id, kind: wire|link, a: {c, t}, b: {c, t|null}, w|l}
    W.forEach(function (w) { ends.push({ id: w.id, kind: 'wire', a: w.a, b: w.b, w: w }); });
    LK.forEach(function (l, i) { ends.push({ id: 'link' + i, kind: 'link', a: l.a, b: { c: l.b.c, t: null }, l: l }); });
    var meets = new Map();
    ends.forEach(function (e) {
      [[e.a, e.b], [e.b, e.a]].forEach(function (p) { if (p[0].t != null) { var k = p[0].c + '\u0000' + p[0].t; if (!meets.has(k)) meets.set(k, []); meets.get(k).push(p[1].c); } });
    });
    var boxes = new Map();
    cols.forEach(function (col, k) {
      col.forEach(function (id) {
        var c = C.get(id);
        var rows = c.terminals.slice().sort(function (a, b) {
          var ka = meets.get(id + '\u0000' + a.id), kb = meets.get(id + '\u0000' + b.id);
          var va = ka ? Math.min.apply(null, ka.map(function (o) { return layer.get(o) * 10 + pos.get(o); })) : 1e9;
          var vb = kb ? Math.min.apply(null, kb.map(function (o) { return layer.get(o) * 10 + pos.get(o); })) : 1e9;
          return va - vb || (a.id < b.id ? -1 : 1);
        });
        boxes.set(id, { id: id, col: k, rows: rows, h: HEAD + Math.max(1, rows.length) * ROW + 4, x: 0, y: 0 });
      });
    });
    function termY(id, t) { var b = boxes.get(id); if (t == null) return b.y + HEAD / 2; var i = b.rows.findIndex(function (r) { return r.id === t; }); return b.y + HEAD + Math.max(0, i) * ROW + ROW / 2; }
    // heights: column 0 from the top; each later column as close as it can be to level with what its boxes meet on the left, in its order
    // (least squares under 'no overlap': pool-adjacent-violators on the boxes' tops less the stack below them); then sweeps both ways level
    // each column with what it meets on both sides, so a chain of parts runs straight instead of stepping down
    function placeColumn(col, k, both) {
      var off = 0, items = col.map(function (id) {
        var b = boxes.get(id), ys = [];
        ends.forEach(function (e) {
          [[e.a, e.b], [e.b, e.a]].forEach(function (p) {
            var other = layer.get(p[1].c);
            if (p[0].c === id && (both ? other !== k : other < k)) ys.push(termY(p[1].c, p[1].t) - (p[0].t == null ? HEAD / 2 : HEAD + Math.max(0, b.rows.findIndex(function (r) { return r.id === p[0].t; })) * ROW + ROW / 2));
          });
        });
        var it = { b: b, off: off, want: ys.length ? ys.reduce(function (a, c) { return a + c; }, 0) / ys.length : null };
        off += b.h + GAP; return it;
      });
      var last = null; items.forEach(function (it) { if (it.want != null) last = it.want - it.off; it.t = it.want != null ? it.want - it.off : last; it.w = it.want != null ? 1 : .01; });
      var first = items.find(function (it) { return it.t != null; }); items.forEach(function (it) { if (it.t == null) it.t = first ? first.t : TOP; });
      var blocks = [];
      items.forEach(function (it) {
        blocks.push({ v: it.t, w: it.w, n: 1 });
        while (blocks.length > 1 && blocks[blocks.length - 2].v > blocks[blocks.length - 1].v) {
          var q = blocks.pop(), p = blocks.pop(), w = p.w + q.w; blocks.push({ v: (p.v * p.w + q.v * q.w) / w, w: w, n: p.n + q.n });
        }
      });
      var i = 0; blocks.forEach(function (bl) { for (var j = 0; j < bl.n; j++, i++) items[i].b.y = bl.v + items[i].off; });
    }
    cols.forEach(function (col, k) { placeColumn(col, k, false); });
    for (var sweep = 0; sweep < 4; sweep++) for (var kc = sweep % 2 ? ncol - 1 : 0; sweep % 2 ? kc >= 0 : kc < ncol; kc += sweep % 2 ? -1 : 1) placeColumn(cols[kc], kc, true);
    var minTop = Infinity; boxes.forEach(function (b) { minTop = Math.min(minTop, b.y); });
    boxes.forEach(function (b) { b.y += TOP - minTop; });
    // routes: a wire leaves the right side of its nearer part and enters the left side of the farther one; across columns it runs in a street (a
    // gap free in every column between); a wire within one column loops out on the right. Vertical runs get their own lane in their channel.
    var segs = new Map();          // channel -> [{y0, y1, r}]
    var routes = ends.map(function (e) {
      var a = e.a, b = e.b;
      if (layer.get(a.c) > layer.get(b.c) || (layer.get(a.c) === layer.get(b.c) && termY(a.c, a.t) > termY(b.c, b.t) && b.t != null)) { var t = a; a = b; b = t; }
      var la = layer.get(a.c), lb = layer.get(b.c), r = { e: e, a: a, b: b, la: la, lb: lb, ya: termY(a.c, a.t), yb: termY(b.c, b.t), same: la === lb };
      function seg(ch, y0, y1, part) { if (!segs.has(ch)) segs.set(ch, []); var s = { y0: Math.min(y0, y1), y1: Math.max(y0, y1), r: r, part: part }; segs.get(ch).push(s); return s; }
      if (r.same) r.v = [seg(la, r.ya, r.yb, 0)];
      else if (lb === la + 1) r.v = [seg(la, r.ya, r.yb, 0)];
      else {
        var free = null;
        for (var k = la + 1; k < lb; k++) {
          var gaps = [], top = TOP - 30;
          cols[k].forEach(function (id) { var bx = boxes.get(id); gaps.push([top, bx.y - 6]); top = bx.y + bx.h + 6; });
          gaps.push([top, 1e6]);
          free = free ? free.flatMap(function (f) { return gaps.map(function (g) { return [Math.max(f[0], g[0]), Math.min(f[1], g[1])]; }).filter(function (g) { return g[1] - g[0] > 8; }); }) : gaps;
        }
        var mid = (r.ya + r.yb) / 2, best = (free || [[mid, mid]]).map(function (g) { return [Math.abs(Math.max(g[0] + 5, Math.min(g[1] - 5, mid)) - mid), g]; }).sort(function (p, q) { return p[0] - q[0]; })[0][1];
        r.street = Math.max(best[0] + 5, Math.min(best[1] - 5, mid));
        r.v = [seg(la, r.ya, r.street, 0), seg(lb - 1, r.street, r.yb, 1)];
      }
      return r;
    });
    // streets that share a gap step apart
    var streets = routes.filter(function (r) { return r.street != null; }).sort(function (p, q) { return p.street - q.street; });
    for (var i = 1; i < streets.length; i++) if (streets[i].street - streets[i - 1].street < 6) streets[i].street = streets[i - 1].street + 6;
    streets.forEach(function (r) { r.v[0].y1 = Math.max(r.ya, r.street); r.v[0].y0 = Math.min(r.ya, r.street); r.v[1].y0 = Math.min(r.street, r.yb); r.v[1].y1 = Math.max(r.street, r.yb); });
    var lanes = new Map();
    segs.forEach(function (list, ch) {
      var last = [];
      list.sort(function (p, q) { return p.y0 - q.y0 || (q.y1 - q.y0) - (p.y1 - p.y0); }).forEach(function (s) {
        var lane = last.findIndex(function (end) { return end < s.y0 - 4; });
        if (lane < 0) { lane = last.length; last.push(0); }
        last[lane] = s.y1; s.lane = lane;
      });
      lanes.set(ch, last.length);
    });
    var entry = Math.max(ENTRY, Math.max.apply(null, [0].concat(W.map(function (w) { return labelWidth(wireLabel(w)); }))) + 14);          // (the longest wire label fits before the box it enters)
    var colX = [LEFT];
    for (var c2 = 0; c2 < ncol; c2++) colX.push(colX[c2] + BW + EXIT + Math.max(1, lanes.get(c2) || 0) * LANE + entry);
    cols.forEach(function (col, k) { col.forEach(function (id) { boxes.get(id).x = colX[k]; }); });
    function laneX(ch, lane) { return colX[ch] + BW + EXIT + lane * LANE; }
    routes.forEach(function (r) {
      var ax = boxes.get(r.a.c).x + BW, bx = r.same ? boxes.get(r.b.c).x + BW : boxes.get(r.b.c).x;
      if (r.street == null) {
        var x = laneX(r.la, r.v[0].lane);
        r.pts = [[ax, r.ya], [x, r.ya], [x, r.yb], [bx, r.yb]];
      } else {
        var x1 = laneX(r.la, r.v[0].lane), x2 = laneX(r.lb - 1, r.v[1].lane);
        r.pts = [[ax, r.ya], [x1, r.ya], [x1, r.street], [x2, r.street], [x2, r.yb], [bx, r.yb]];
      }
      r.lab = r.same ? { x: laneX(r.la, r.v[0].lane) + 6, y: (r.ya + r.yb) / 2 + 3 } : { x: bx - entry + 8, y: r.yb - 4 };
    });
    var width = colX[ncol] + LEFT, height = 0;
    boxes.forEach(function (b) { height = Math.max(height, b.y + b.h); });
    routes.forEach(function (r) { if (r.street != null) height = Math.max(height, r.street + 10); });
    return { boxes: boxes, routes: routes, cols: cols, width: Math.max(width, 760), height: height + 26, diagram: height + 26 };
  }

  // ---------------- drawing ----------------
  function glyph(kind) { return UIKit.d('wire-' + kind); }          // (a part's kind, 16 x 12 at its box's top right: the kit's drawing, ui-kit.js; '' for none)
  function trunc(s, n) { s = String(s || ''); return s.length > n ? s.slice(0, n - 1) + '…' : s; }
  function endGlyph(x, y, side, joint, k) {
    var d = side === 'right' ? 1 : -1, cx = x + d * 4;
    if (joint === 'solder') return '<rect class="end fc-' + k + '" x="' + (cx - 2.6) + '" y="' + (y - 2.6) + '" width="5.2" height="5.2"/>';
    if (joint === 'splice') return '<circle class="end fc-' + k + '" cx="' + cx + '" cy="' + y + '" r="2.8"/>';
    if (joint === 'plug') return '<rect class="end c-' + k + '" x="' + (cx - 3) + '" y="' + (y - 2.6) + '" width="6" height="5.2" fill="var(--bg)"/>';
    if (joint === 'through') return '<path class="end c-' + k + '" d="M' + (cx - 1.6) + ' ' + (y - 4) + 'v8M' + (cx + 1.6) + ' ' + (y - 4) + 'v8"/>';
    if (joint === 'own') return '';
    return '<circle class="end c-' + k + '" cx="' + cx + '" cy="' + y + '" r="2.6" fill="var(--bg)"/>';
  }
  function pathD(pts) {          // straight runs with 3 mm corner radii
    var d = 'M' + pts[0][0] + ' ' + pts[0][1];
    for (var i = 1; i < pts.length - 1; i++) {
      var p = pts[i - 1], q = pts[i], n = pts[i + 1];
      var l1 = Math.hypot(q[0] - p[0], q[1] - p[1]), l2 = Math.hypot(n[0] - q[0], n[1] - q[1]), r = Math.min(4, l1 / 2, l2 / 2);
      if (r < .5) { d += 'L' + q[0] + ' ' + q[1]; continue; }
      var a = [q[0] - (q[0] - p[0]) / l1 * r, q[1] - (q[1] - p[1]) / l1 * r], b = [q[0] + (n[0] - q[0]) / l2 * r, q[1] + (n[1] - q[1]) / l2 * r];
      d += 'L' + a[0].toFixed(1) + ' ' + a[1].toFixed(1) + 'Q' + q[0] + ' ' + q[1] + ' ' + b[0].toFixed(1) + ' ' + b[1].toFixed(1);
    }
    var last = pts[pts.length - 1];
    return d + 'L' + last[0] + ' ' + last[1];
  }
  function wireLabel(w) { return w.id + ' · ' + gaugeShort(w.gauge).replace(/\s*AWG$/i, '') + ' · ' + (w.lead ? 'lead' : w.cutMm == null ? '?' : Math.round(w.cutMm)); }          // (id · AWG · cut mm: the legend says so)
  function labelWidth(t) { return t.length * 5.75 + 19; }          // (its colour square, a character's room, then its words: see TAG_TEXT)
  var TAG_TEXT = 13;          // (12 Dec, the lane's checker: "the colour square covers the wire id's first letter ('W6' reads as '■6')": the words start a character's width past the 7-unit square, they began 2.6 units past it, under 1 px at the dock's fit)
  function wireTitle(m, w) {
    return w.id + ': ' + endName(m, w.a) + ' to ' + endName(m, w.b) + '. ' + [w.gauge, w.colour, w.lead ? 'factory lead' : 'cut ' + mm(w.cutMm), circ(m, w.circuit).name].filter(Boolean).join(', ') +
      '. Ends: ' + (w.a.connector || JOINT_WORDS[w.a.joint] || 'not stated') + ' / ' + (w.b.connector || JOINT_WORDS[w.b.joint] || 'not stated') + '.';
  }
  function svgMarkup(m, L, opts) {
    opts = opts || {};
    var o = [], W = L.width, H = L.height, list = !opts.excerpt;
    var rows = list ? m.wires.length + 2 : 0, tableY = L.diagram + 34, totalH = list ? tableY + rows * 14 + 30 : H;
    o.push('<svg xmlns="http://www.w3.org/2000/svg" class="ew-svg" viewBox="0 0 ' + W + ' ' + totalH + '" data-w="' + W + '" data-h="' + totalH + '" data-dh="' + L.diagram +
      '" role="img" aria-label="' + esc((opts.excerpt ? 'Schematic excerpt: ' : 'Wiring schematic: ') + m.components.length + ' parts, ' + m.wires.length + ' wires') + '">');
    if (!opts.excerpt) {
      o.push('<text class="ttl" x="' + LEFT + '" y="24" font-size="17">' + esc('WIRING SCHEMATIC · ' + String(m.name || '').toUpperCase()) + '</text>');
      var x = LEFT, y = 48;
      (m.circuits || []).forEach(function (c) {
        o.push('<line class="ln c-' + c.kind + '" x1="' + x + '" y1="' + (y - 4) + '" x2="' + (x + 22) + '" y2="' + (y - 4) + '"/><text class="tx em" x="' + (x + 28) + '" y="' + y + '" font-size="10.5">' + esc(c.name) + ' (' + c.wires.length + ')</text>');
        x += 46 + c.name.length * 6.6 + 22;
      });
      x += 16;
      [['solder', 'solder cup or tab'], ['splice', 'spliced to a lead'], ['plug', 'plug'], ['through', 'through the grommet'], ['spec', 'see its note']].forEach(function (g) {
        o.push(endGlyph(x - 4, y - 4, 'right', g[0], 'other') + '<text class="mu" x="' + (x + 8) + '" y="' + y + '" font-size="10">' + g[1] + '</text>');
        x += 22 + g[1].length * 6.1;
      });
      o.push('<text class="mu" x="' + LEFT + '" y="66" font-size="9.5">' + esc('A wire: its id · gauge (AWG) · cut length (mm), its insulation colour in the square. Drawn from the wiring solve ' + (m.key || '') + '.') + '</text>');
    }
    // wires under the parts
    o.push('<g class="ew-wires">');
    L.routes.forEach(function (r) {
      var e = r.e, w = e.w, k = w ? ckind(m, w) : 'other', d = pathD(r.pts);
      if (e.kind === 'link') {
        o.push('<g class="ew-l" data-link="' + esc(e.id) + '"><path class="link" d="' + d + '"/><text class="mu" x="' + r.lab.x + '" y="' + r.lab.y + '" font-size="9.5">plugs in</text><title>' +
          esc(endName(m, e.a) + ': ' + (comp(m, e.b.c) || {}).label + ' plugs into it (no wire)') + '</title></g>');
        return;
      }
      var multi = (w.conductors || 1) > 1 ? ' multi' : '';
      var t = wireLabel(w), tw = labelWidth(t);
      var sideA = 'right', sideB = r.same ? 'right' : 'left';
      var ea = r.a === e.a ? w.a : w.b, eb = r.a === e.a ? w.b : w.a;
      o.push('<g class="ew-w" data-wire="' + esc(w.id) + '"><title>' + esc(wireTitle(m, w)) + '</title><path class="hit" d="' + d + '"/><path class="halo" d="' + d + '"/><path class="ln c-' + k + multi + '" d="' + d + '"/>' +
        endGlyph(r.pts[0][0], r.pts[0][1], sideA, ea.joint, k) + endGlyph(r.pts[r.pts.length - 1][0], r.pts[r.pts.length - 1][1], sideB, eb.joint, k) +
        '<g class="lab"><rect class="bg" x="' + (r.lab.x - 2) + '" y="' + (r.lab.y - 9) + '" width="' + tw + '" height="11"/><rect class="sw" x="' + r.lab.x + '" y="' + (r.lab.y - 7.5) + '" width="7" height="7" fill="' + esc(w.hex) + '"/>' +
        '<text class="tx em" x="' + (r.lab.x + TAG_TEXT) + '" y="' + r.lab.y + '" font-size="9.5">' + esc(t) + '</text></g></g>');
    });
    o.push('</g><g class="ew-comps">');
    L.boxes.forEach(function (b) {
      var c = comp(m, b.id), g = glyph(c.kind);
      o.push('<g class="ew-c" data-comp="' + esc(c.id) + '"><title>' + esc(c.label + ': ' + c.name) + '</title><rect class="box" x="' + b.x + '" y="' + b.y + '" width="' + BW + '" height="' + b.h + '" rx="2"/>' +
        '<rect class="head" x="' + b.x + '" y="' + b.y + '" width="' + BW + '" height="' + (HEAD - 4) + '" rx="2"/>' +
        '<text class="ttl" x="' + (b.x + 7) + '" y="' + (b.y + 13) + '" font-size="10.5">' + esc(trunc(c.label.toUpperCase(), c.rating ? 11 : 16)) + (c.rating ? ' <tspan class="tx em">' + esc(c.rating) + '</tspan>' : '') + '</text>' +
        '<text class="mu" x="' + (b.x + 7) + '" y="' + (b.y + 23) + '" font-size="7.8">' + esc(trunc(short(c.name.split(':')[0]) || kindWord(c), 28)) + '</text>' +
        (g ? '<path class="gl" transform="translate(' + (b.x + BW - 20) + ' ' + (b.y + 4) + ')" d="' + g + '"/>' : ''));
      b.rows.forEach(function (t, i) {
        var y = b.y + HEAD + i * ROW;
        o.push((i ? '<line class="row" x1="' + b.x + '" y1="' + y + '" x2="' + (b.x + BW) + '" y2="' + y + '"/>' : '') +
          '<text class="' + (t.wired ? 'tx em' : 'off') + '" x="' + (b.x + 7) + '" y="' + (y + 11.5) + '" font-size="9">' + esc(trunc(short(t.label) || t.id, 18)) + '<title>' + esc(t.label + (t.wired ? '' : ' (not used)')) + '</title></text>' +
          '<text class="mu" x="' + (b.x + BW - 6) + '" y="' + (y + 11.5) + '" font-size="8" text-anchor="end">' + esc(trunc(t.id, 6)) + '</text>');
      });
      o.push('</g>');
    });
    o.push('</g>');
    if (list) {          // the wire list under the drawing: every wire's ends, gauge, colour, length, connectors and circuit
      var cols = [['WIRE', 6], ['FROM', 30], ['TO', 30], ['GAUGE', 11], ['COLOUR', 8], ['CUT', 8], ['ENDS', 46], ['CIRCUIT', 14]], cw = 5.75, xs = [LEFT];
      cols.forEach(function (c, i) { xs.push(xs[i] + c[1] * cw + 8); });
      o.push('<g class="tbl"><text class="ttl" x="' + LEFT + '" y="' + (tableY - 12) + '" font-size="12">WIRE LIST</text>');
      cols.forEach(function (c, i) { o.push('<text class="mu em" x="' + xs[i] + '" y="' + (tableY + 4) + '" font-size="9">' + c[0] + '</text>'); });
      m.wires.forEach(function (w, j) {
        var y = tableY + 18 + j * 14, k = ckind(m, w);
        var cells = [w.id, endName(m, w.a), endName(m, w.b), w.gauge, w.colour, w.lead ? 'lead' : mm(w.cutMm),
          (w.a.connector || JOINT_WORDS[w.a.joint] || 'not stated') + ' / ' + (w.b.connector || JOINT_WORDS[w.b.joint] || 'not stated'), circ(m, w.circuit).name];
        o.push('<g data-wire="' + esc(w.id) + '"><line x1="' + LEFT + '" y1="' + (y - 10) + '" x2="' + xs[xs.length - 1] + '" y2="' + (y - 10) + '"/>');
        cells.forEach(function (v, i) { o.push('<text class="' + (i === 0 ? 'tx em' : i === 7 ? 'em fc-' + k : 'tx') + '" x="' + xs[i] + '" y="' + y + '" font-size="9">' + esc(trunc(v, cols[i][1])) + '</text>'); });
        o.push('</g>');
      });
      o.push('</g>');
    }
    o.push('</svg>');
    return o.join('');
  }

  // ---------------- the dock: the schematic or the realistic drawing, with zoom and pan ----------------
  // (12 Dec) On a desk the dock lies over the 3D view's bottom or top: its edge or its title row drags its height, the dock icon moves it to
  // the other side, and both are kept in this browser. On a tablet or a phone it is a block of the guide's panel; its bottom edge drags its height. The
  // 3D view frames in what the dock leaves free (BoardViewer.cover, review8.js). SCHEMATIC | REALISTIC: one switch between the schematic and the
  // realistic drawing (wiring-real.js), kept too.
  var DOCK_KEY = 'folding-board-wiring-dock', KIND_KEY = 'folding-board-wiring-view', MIN_DOCK = 150, MIN_FREE = 150;
  function minFree() {          // (on a desk the 3D view's tool column stays whole beside the dock: its height, its 12 px top and 24 px more; at least MIN_FREE)
    var vt = $('vt'), h = vt && vt.offsetHeight; return Math.max(MIN_FREE, h ? h + 12 + 24 : 0);
  }
  var DK = (function () {
    var d = {}; try { d = JSON.parse(localStorage.getItem(DOCK_KEY) || '{}') || {}; } catch (e) { d = {}; }
    return { side: d.side === 'top' ? 'top' : 'bottom', frac: typeof d.frac === 'number' && d.frac > 0 && d.frac < 1 ? d.frac : null, phone: typeof d.phone === 'number' && d.phone >= 100 ? d.phone : null };
  })();
  try { if (localStorage.getItem(KIND_KEY) === 'real') E.kind = 'real'; } catch (e) { /* storage blocked: the schematic */ }
  function saveDock() { try { localStorage.setItem(DOCK_KEY, JSON.stringify(DK)); } catch (e) { /* storage blocked: this visit only */ } }
  var SIDE_ICON = { top: UIKit.d('dockTop'), bottom: UIKit.d('dockBottom') };          // (the dock where the click moves it: the kit's drawings, ui-kit.js)
  function ensureUI() {
    if (!document.querySelector('#ws-assembly .aw-work')) return false;
    if (!$('ew-dock')) {
      var dock = document.createElement('section'); dock.id = 'ew-dock'; dock.setAttribute('aria-label', 'Wiring diagram');
      dock.innerHTML = '<div class="ew-sash" role="separator" aria-orientation="horizontal" tabindex="0" aria-label="Wiring panel height" title="Drag: the panel\'s height · double-click: half the view"></div>' +
        '<header class="ew-dh"><span class="seg ew-kind" role="group" aria-label="Wiring drawing"><button type="button" data-ew-kind="schematic" aria-pressed="true">Schematic</button>' +
        '<button type="button" data-ew-kind="real" aria-pressed="false">Realistic</button></span><span id="ew-info" role="status"></span><span class="ew-tools">' +
        '<button type="button" class="ib" data-z="out" title="Zoom out" aria-label="Zoom out">' + UIKit.icon('zoomOut') + '</button>' +
        '<button type="button" class="ib" data-z="in" title="Zoom in" aria-label="Zoom in">' + UIKit.icon('zoomIn') + '</button>' +
        '<button type="button" class="ib" data-z="fit" title="Fit the drawing" aria-label="Fit the drawing">' + UIKit.icon('fit') + '</button>' +
        '<button type="button" class="ib" data-z="print" title="Print the drawing" aria-label="Print the drawing">' + UIKit.icon('print') + '</button>' +
        '<button type="button" class="ib" data-z="side" title="Dock at the top" aria-label="Dock at the top">' + UIKit.icon('dockTop') + '</button>' +
        '</span></header><div class="ew-pane" id="ew-pane" tabindex="0" aria-label="Wiring schematic: drag to pan, wheel or pinch to zoom, click a wire or a part"></div>' +
        '<div class="ew-pane" id="ew-real" tabindex="0" hidden aria-label="Realistic wiring drawing: drag to pan, wheel or pinch to zoom, click a wire or a part"></div>';
      dock.querySelector('.ew-tools').addEventListener('click', function (e) {
        var b = e.target.closest('[data-z]'); if (!b) return;
        var z = b.dataset.z;
        if (z === 'print') printSchematic();
        else if (z === 'fit') fit(true);
        else if (z === 'side') { DK.side = DK.side === 'top' ? 'bottom' : 'top'; saveDock(); applyDock(); requestAnimationFrame(function () { autoView(); redraw3d(); }); }
        else zoomBy(z === 'in' ? 1.4 : 1 / 1.4);
      });
      dock.querySelector('.ew-kind').addEventListener('click', function (e) { var b = e.target.closest('[data-ew-kind]'); if (b) setKind(b.dataset.ewKind, true); });
      var sash = dock.querySelector('.ew-sash');
      sash.addEventListener('pointerdown', dragHeight);
      dock.querySelector('.ew-dh').addEventListener('pointerdown', function (e) { if (desk()) dragHeight(e); });          // (the title row drags on a desk only: in the guide's panel a finger on it scrolls the panel; its edge resizes)
      sash.addEventListener('dblclick', function () { if (desk()) DK.frac = null; else DK.phone = null; saveDock(); applyDock(); });
      sash.addEventListener('keydown', function (e) {
        var grow = { ArrowUp: desk() && DK.side === 'bottom' ? 1 : -1, ArrowDown: desk() && DK.side === 'bottom' ? -1 : 1 }[e.key];
        if (grow) setHeight(dock.getBoundingClientRect().height + grow * 24, true);
        else if (e.key === 'Home') { if (desk()) DK.frac = null; else DK.phone = null; saveDock(); applyDock(); } else return;
        e.preventDefault();
      });
      paneEvents(dock.querySelector('#ew-pane')); paneEvents(dock.querySelector('#ew-real'));
      var legend = document.createElement('div'); legend.id = 'ew-legend3d'; legend.setAttribute('aria-label', 'Circuit colours');
      ($('view') || document.body).appendChild(legend);
      var print = document.createElement('div'); print.id = 'ew-print'; document.body.appendChild(print);
      E.mq.addEventListener('change', placeDock);
      if ($('view')) new ResizeObserver(function () { if (document.body.classList.contains('ew-on')) applyDock(); }).observe($('view'));
      placeDock(dock);
      setKind(E.kind, false);
    }
    return true;
  }
  function desk() { var d = $('ew-dock'); return !!d && !!$('view') && d.parentNode === $('view'); }
  function redraw3d() { if (window.BoardViewer && BoardViewer.redraw) BoardViewer.redraw(); }
  function placeDock(dock) {
    dock = dock && dock.nodeType ? dock : $('ew-dock'); if (!dock) return;
    if (E.mq.matches) {
      var nav = document.querySelector('#ws-assembly .aw-nav');
      if (nav && dock.previousElementSibling !== nav) nav.after(dock);
    } else if ($('view') && dock.parentNode !== $('view')) $('view').appendChild(dock);
    applyDock();
    requestAnimationFrame(function () { applyDock(); autoView(); redraw3d(); });
  }
  function limits() {          // [lowest, highest] height of the dock: on a desk the view's tool column stays free (minFree)
    var vh = desk() ? Math.max(1, $('view').clientHeight) : Math.max(1, window.innerHeight);
    return desk() ? [Math.min(MIN_DOCK, vh * .45), Math.max(Math.min(MIN_DOCK, vh * .45), vh - minFree())] : [MIN_DOCK, Math.max(MIN_DOCK, vh * .8)];
  }
  function dockPx() {          // the height the dock is given: the one kept, else half the 3D view (at most 560 px) on a desk, else min(46 % of the screen, 340 px)
    var lim = limits(), vh = Math.max(1, $('view') ? $('view').clientHeight : window.innerHeight);
    var want = desk() ? (DK.frac != null ? DK.frac * vh : Math.min(vh * .5, 560)) : (DK.phone != null ? DK.phone : Math.min(window.innerHeight * .46, 340));
    return Math.round(Math.max(lim[0], Math.min(lim[1], want)));
  }
  function applyDock(px) {          // the dock's side and height, the 3D view's tools out of its way, and what it covers of the 3D view
    var d = $('ew-dock'); if (!d) return;
    if (desk() && $('view').clientHeight < 2) return;          // (the view hidden: print, another workspace; its size and cover stay as they are)
    var onDesk = desk(), h = Math.round(px != null ? px : dockPx()), lim = limits();
    d.dataset.side = onDesk ? DK.side : 'panel';
    document.body.classList.toggle('ew-top', onDesk && DK.side === 'top');
    if (onDesk) { $('view').style.setProperty('--ew-h', h + 'px'); d.style.height = ''; }
    else { if ($('view')) $('view').style.removeProperty('--ew-h'); d.style.height = h + 'px'; }
    var s = d.querySelector('.ew-sash');
    if (s) { s.setAttribute('aria-valuenow', String(h)); s.setAttribute('aria-valuemin', String(Math.round(lim[0]))); s.setAttribute('aria-valuemax', String(Math.round(lim[1]))); }
    var b = d.querySelector('[data-z="side"]');
    if (b) { var to = DK.side === 'top' ? 'bottom' : 'top', t = 'Dock at the ' + to; b.title = t; b.setAttribute('aria-label', t); b.querySelector('path').setAttribute('d', SIDE_ICON[to]); b.hidden = !onDesk; }
    syncCover();
  }
  function setHeight(px, keep) {
    var d = $('ew-dock'); if (!d) return;
    var lim = limits(), h = Math.round(Math.max(lim[0], Math.min(lim[1], px)));
    if (keep) { if (desk()) DK.frac = h / Math.max(1, $('view').clientHeight); else DK.phone = h; saveDock(); }
    applyDock(h);
  }
  function dragHeight(e) {          // the edge or the title row (not its buttons): drag the dock's height
    if (e.button !== 0 || (e.target.closest && e.target.closest('button,a,select,input'))) return;
    var d = $('ew-dock'), id = e.pointerId, h0 = d.getBoundingClientRect().height, y0 = e.clientY, moved = false, sign = desk() && DK.side === 'bottom' ? -1 : 1;
    function mv(ev) {          // (followed on the window: the pointer soon leaves the 10 px edge for the 3D view)
      if (ev.pointerId !== id) return;
      var dy = ev.clientY - y0; if (!moved && Math.abs(dy) < 3) return;
      moved = true; document.body.classList.add('ew-resizing'); setHeight(h0 + sign * dy, false);
    }
    function up(ev) {
      if (ev.pointerId !== id) return;
      window.removeEventListener('pointermove', mv, true); window.removeEventListener('pointerup', up, true); window.removeEventListener('pointercancel', up, true);
      document.body.classList.remove('ew-resizing');
      if (moved) { setHeight(h0 + sign * (ev.clientY - y0), true); requestAnimationFrame(autoView); }          // (where the pointer is let go: a last move the browser merged still counts)
    }
    window.addEventListener('pointermove', mv, true); window.addEventListener('pointerup', up, true); window.addEventListener('pointercancel', up, true);
    e.preventDefault();
  }
  function syncCover() {          // what the dock covers of the 3D canvas: the viewer frames in the rest
    if (!window.BoardViewer || !BoardViewer.cover || !BoardViewer.canvas) return;
    var d = $('ew-dock'), b = document.body, r = BoardViewer.canvas.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return;          // (the canvas hidden, as in print: nothing to frame)
    if (!b.classList.contains('in-assembly')) return;          // (13 Dec: another workspace frames by its own dock: Manufacturing's COMPONENTS, review8.js)
    if (!d || !desk() || !b.classList.contains('ew-on') || !d.getClientRects().length) { BoardViewer.cover({ top: 0, bottom: 0 }); return; }
    var q = d.getBoundingClientRect();
    BoardViewer.cover(DK.side === 'top' ? { top: Math.max(0, Math.min(r.height, q.bottom - r.top)), bottom: 0 } : { top: 0, bottom: Math.max(0, Math.min(r.height, r.bottom - q.top)) });
  }
  function setKind(kind, keep) {          // SCHEMATIC | REALISTIC
    kind = kind === 'real' ? 'real' : 'schematic'; E.kind = kind;
    if (keep) { try { localStorage.setItem(KIND_KEY, kind); } catch (e) { /* this visit only */ } }
    var d = $('ew-dock'); if (!d) return;
    d.querySelectorAll('[data-ew-kind]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.ewKind === kind)); });
    $('ew-pane').hidden = kind !== 'schematic'; $('ew-real').hidden = kind !== 'real';
    if (kind === 'real') drawReal();
    E.hover = null; paintSel();
    requestAnimationFrame(autoView);
  }
  function drawReal() {          // the realistic drawing of the model in view (wiring-real.js), made when first shown and again for another model or theme
    var p = $('ew-real'), m = E.model; if (!p) return;
    if (!m) { p.innerHTML = ''; E.realKey = null; return; }
    var key = (E.ctx ? E.ctx.key : '') + '|' + (m.key || '') + '|' + theme();
    if (E.realKey === key && p.querySelector('svg')) return;
    var R = window.BoardWiringReal ? BoardWiringReal.markup(m, { theme: theme(), layoutOf: layoutModel }) : { svg: '', why: 'The realistic drawing is not in this page.' };
    p.innerHTML = R.svg || '<p class="ew-empty">' + esc(R.why || 'No realistic drawing.') + '</p>';
    E.realKey = key; E.vs.real = { view: null, mode: E.stepSel ? 'focus' : 'fit' };
    paintSel();
  }
  function pane() { return E.kind === 'real' ? $('ew-real') : $('ew-pane'); }
  function svgEl() { var p = pane(); return p && p.querySelector('svg'); }
  function applyView() {
    var s = svgEl(), p = pane(), v = VS().view; if (!s || !p || !v) return;
    var w = Math.max(1, p.clientWidth), h = Math.max(1, p.clientHeight), k = v.k;
    s.setAttribute('viewBox', [v.cx - w / 2 / k, v.cy - h / 2 / k, w / k, h / k].map(function (x) { return x.toFixed(2); }).join(' '));
    s.setAttribute('preserveAspectRatio', 'xMidYMid meet');
  }
  function fitK() { var s = svgEl(), p = pane(); if (!s || !p) return 1; return Math.min(p.clientWidth / +s.dataset.w, p.clientHeight / +s.dataset.dh) * .97; }
  // the view follows what it shows: 'fit' the whole drawing, 'focus' what is picked (at a scale its words read), 'user' where a hand left it;
  // a resized pane keeps the same kind of view
  function fit(user) {
    var s = svgEl(), p = pane(); if (!s || !p || !p.clientWidth) return;
    E.vs[E.kind] = { view: { k: fitK(), cx: +s.dataset.w / 2, cy: +s.dataset.dh / 2 }, mode: 'fit' };
    applyView();
  }
  function zoomBy(f, sx, sy) {
    var p = pane(), v = VS().view; if (!p || !v) return;
    var w = p.clientWidth, h = p.clientHeight; if (sx == null) { sx = w / 2; sy = h / 2; }
    var k = Math.max(fitK() * .6, Math.min(6, v.k * f)), px = v.cx + (sx - w / 2) / v.k, py = v.cy + (sy - h / 2) / v.k;
    E.vs[E.kind] = { view: { k: k, cx: px - (sx - w / 2) / k, cy: py - (sy - h / 2) / k }, mode: 'user' };
    applyView();
  }
  function focusEl(sel) {
    var s = svgEl(); if (!s || !sel) return null;
    return s.querySelector(sel.wire ? '.ew-wires>[data-wire="' + sel.wire + '"]' : '.ew-comps>[data-comp="' + sel.comp + '"]');
  }
  function centreOn(box) {          // (what is picked into view, at a scale where its words read)
    var p = pane(); if (!p || !box || !p.clientWidth) return;
    if (!VS().view) fit(false);
    var k = Math.max(VS().view.k, Math.min(1.1, Math.min(p.clientWidth / (box.width + 80), p.clientHeight / (box.height + 80))));
    E.vs[E.kind] = { view: { k: k, cx: box.x + box.width / 2, cy: box.y + box.height / 2 }, mode: 'focus' };
    applyView();
  }
  function autoView() {
    var v = VS(); if (v.mode === 'user' && v.view) return applyView();
    var g = v.mode === 'focus' && focusEl(current());
    if (g) centreOn(g.getBBox()); else fit(false);
  }
  function paneEvents(p) {
    var ptrs = new Map(), drag = null, pinch = null;
    p.addEventListener('wheel', function (e) { e.preventDefault(); var r = p.getBoundingClientRect(); zoomBy(Math.exp(-e.deltaY * .0015), e.clientX - r.left, e.clientY - r.top); }, { passive: false });
    p.addEventListener('pointerdown', function (e) {
      ptrs.set(e.pointerId, [e.clientX, e.clientY]);
      if (ptrs.size === 2) { var v = Array.from(ptrs.values()); pinch = { d: Math.hypot(v[0][0] - v[1][0], v[0][1] - v[1][1]) }; drag = null; return; }
      drag = { x: e.clientX, y: e.clientY, moved: 0, target: e.target };
    });
    p.addEventListener('pointermove', function (e) {
      if (!ptrs.has(e.pointerId)) { hoverAt(e.target); return; }
      ptrs.set(e.pointerId, [e.clientX, e.clientY]);
      if (pinch && ptrs.size === 2) {
        var v = Array.from(ptrs.values()), d = Math.hypot(v[0][0] - v[1][0], v[0][1] - v[1][1]), r = p.getBoundingClientRect();
        zoomBy(d / Math.max(1, pinch.d), (v[0][0] + v[1][0]) / 2 - r.left, (v[0][1] + v[1][1]) / 2 - r.top); pinch.d = d; return;
      }
      var view = VS().view; if (!drag || !view) return;
      var dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag.x = e.clientX; drag.y = e.clientY; drag.moved += Math.abs(dx) + Math.abs(dy);
      if (drag.moved > 4) { if (!p.classList.contains('drag')) { p.classList.add('drag'); try { p.setPointerCapture(e.pointerId); } catch (x) { /* gone */ } } view.cx -= dx / view.k; view.cy -= dy / view.k; VS().mode = 'user'; applyView(); }
    });
    function up(e) {
      var was = drag; ptrs.delete(e.pointerId); if (ptrs.size < 2) pinch = null;
      p.classList.remove('drag');
      if (e.type === 'pointerup' && was && was.moved <= 4 && !ptrs.size) clickAt(was.target);
      if (!ptrs.size) drag = null;
    }
    p.addEventListener('pointerup', up); p.addEventListener('pointercancel', up);
    p.addEventListener('pointerleave', function () { hoverAt(null); });
    p.addEventListener('keydown', function (e) {
      var view = VS().view, step = 60 / ((view && view.k) || 1);
      var mv = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
      if (e.key === '+' || e.key === '=') zoomBy(1.3); else if (e.key === '-') zoomBy(1 / 1.3); else if (e.key === '0') fit(true);
      else if (mv && view) { view.cx += mv[0] * step; view.cy += mv[1] * step; VS().mode = 'user'; applyView(); }
      else if (e.key === 'Escape' && E.sel) { pick(null, 'schematic'); } else return;
      e.preventDefault();
    });
    new ResizeObserver(function () { if (pane() === p) autoView(); }).observe(p);
  }
  function hoverAt(t) {
    var g = t && t.closest && t.closest('[data-wire],[data-comp]'), s = svgEl(); if (!s) return;
    var h = g ? (g.dataset.wire ? 'w:' + g.dataset.wire : 'c:' + g.dataset.comp) : null;
    if (h === E.hover) return; E.hover = h;
    s.querySelectorAll('.hov').forEach(function (n) { n.classList.remove('hov'); });
    if (g && g.closest('.ew-wires,.ew-comps')) g.classList.add('hov');
    else if (g && g.closest('.ew-tags')) {          // (a word over the realistic drawing: its wire or part lights, and the word)
      var main = s.querySelector(g.dataset.wire ? '.ew-wires>[data-wire="' + attr(g.dataset.wire) + '"]' : '.ew-comps>[data-comp="' + attr(g.dataset.comp) + '"]');
      if (main) main.classList.add('hov'); g.classList.add('hov');
    }
    info();
  }
  function attr(v) { return String(v).replace(/[\\"]/g, '\\$&'); }
  function clickAt(t) {
    var g = t && t.closest && t.closest('[data-wire],[data-comp]');
    pick(g ? (g.dataset.wire ? { wire: g.dataset.wire } : { comp: g.dataset.comp }) : null, 'schematic');
  }

  // ---------------- what is picked: in the schematic, in 3D, in the card ----------------
  function current() { return E.sel || E.stepSel; }
  function paintSel() {          // (both drawings: the schematic and the realistic one show the same pick)
    var svgs = [$('ew-pane'), $('ew-real')].map(function (p) { return p && p.querySelector('svg'); }).filter(Boolean); if (!svgs.length || !E.model) { info(); return; }
    var sel = current(), m = E.model, on = new Set(), lit = new Set();
    if (sel && sel.wire) { on.add('w:' + sel.wire); var w = wire(m, sel.wire); if (w) { lit.add('c:' + w.a.c); lit.add('c:' + w.b.c); } }
    if (sel && sel.comp) { on.add('c:' + sel.comp); m.wires.forEach(function (w) { if (w.a.c === sel.comp || w.b.c === sel.comp) { lit.add('w:' + w.id); lit.add('c:' + (w.a.c === sel.comp ? w.b.c : w.a.c)); } }); }
    svgs.forEach(function (s) { s.querySelectorAll('.ew-wires>[data-wire],.ew-comps>[data-comp],.ew-wires>[data-link],.ew-tags>[data-wire],.ew-tags>[data-comp]').forEach(function (g) {          // (.ew-tags: the realistic drawing's words, a pick as their wire or part)
      var k = g.dataset.wire ? 'w:' + g.dataset.wire : g.dataset.comp ? 'c:' + g.dataset.comp : null;
      g.classList.toggle('on', !!k && on.has(k));
      g.classList.toggle('dim', !!sel && !(k && (on.has(k) || lit.has(k))));
    }); });
    document.querySelectorAll('#as-content [data-ew-comp]').forEach(function (li) { li.classList.toggle('on', !!(sel && sel.comp === li.dataset.ewComp)); });
    info();
  }
  function info() {
    var el = $('ew-info'), m = E.model; if (!el) return;
    if (!m) { el.textContent = ''; return; }
    var h = E.hover, sel = current(), w, c;
    var it = h ? (h[0] === 'w' ? { wire: h.slice(2) } : { comp: h.slice(2) }) : sel;
    if (it && it.wire && (w = wire(m, it.wire))) el.innerHTML = '<b>' + esc(w.id) + '</b> · ' + esc(endName(m, w.a) + ' → ' + endName(m, w.b)) + ' · ' + esc([w.gauge, w.colour, w.lead ? 'factory lead' : 'cut ' + mm(w.cutMm), circ(m, w.circuit).name].join(' · '));
    else if (it && it.comp && (c = comp(m, it.comp))) el.innerHTML = '<b>' + esc(c.label) + '</b>' + (c.rating ? ' · ' + esc(c.rating) : '') + ' · ' + esc(kindWord(c)) + ' · ' + esc(c.name);
    else el.textContent = m.components.length + ' parts · ' + m.wires.length + ' wires · ' + fuses(m).length + ' fuses · drag to pan, wheel or pinch to zoom';
  }
  function sceneFor(sel, fly) {
    if (!window.BoardViewer || !BoardViewer.assemblyScene || !E.model) return;
    var m = E.model, ctx = E.ctx, op = ctx.op, P = PAL[theme()], colors = {};
    m.wires.forEach(function (w) { colors[w.part] = hexRGB(P[ckind(m, w)] || P.other); });
    var has = function (id) { return id && BoardViewer.has(id); };
    var all = m.wires.map(function (w) { return w.part; }).concat(m.components.map(function (c) { return c.part; })).filter(has);
    var dup = m.wires.map(function (w) { return w.cad; }).filter(has);
    var kind = op.wiring && op.wiring.kind, focus, frame = null, show = [], camera = null;
    if (sel && sel.wire) { var w = wire(m, sel.wire); focus = [w.part, comp(m, w.a.c).part, comp(m, w.b.c).part].filter(has); frame = focus; show = focus; }
    else if (sel && sel.comp) {
      var c = comp(m, sel.comp); focus = [c.part].concat(m.wires.filter(function (w) { return w.a.c === c.id || w.b.c === c.id; }).map(function (w) { return w.part; })).filter(has);
      frame = focus; show = focus;
    } else if (ctx.sub < 0 || kind === 'check') {          // (the whole harness; the energy source, out of the board while it is wired, as a ghost)
      var src = new Set((m.sources || []).map(function (s) { var q = comp(m, s); return q && q.part; }));
      focus = all.filter(function (id) { return !src.has(id); }); frame = focus; show = all;
      var first = ctx.section.ops.find(function (o) { return o.wiring && o.wiring.kind === 'wire' && o.camera; });
      camera = first ? first.camera : null;          // (the side the guide's wire steps look from: the open bottom)
    }
    else focus = (op.ids || []).filter(has);
    BoardViewer.assemblyScene({ colors: colors, focus: focus.length ? focus : all, show: show, hide: dup, frame: frame, fly: !!fly, camera: camera });
  }
  function pick(sel, from) {
    E.sel = sel && E.stepSel && ((sel.wire && sel.wire === E.stepSel.wire) || (sel.comp && sel.comp === E.stepSel.comp)) ? null : sel;
    paintSel();
    sceneFor(current(), true);
    if (from !== 'schematic' && sel) { var g = focusEl(sel); if (g) centreOn(g.getBBox()); }          // (from 3D or the card: into view in the schematic)
  }
  document.addEventListener('board-assembly-pick', function (e) {
    var m = E.model, id = e.detail && e.detail.id; if (!m || !document.body.classList.contains('ew-on')) return;
    var w = id && m.wires.find(function (x) { return x.part === id || x.cad === id; }), c = !w && id && m.components.find(function (x) { return x.part === id; });
    pick(w ? { wire: w.id } : c ? { comp: c.id } : null, '3d');
  });
  new MutationObserver(function () {
    if (E.model && document.body.classList.contains('ew-on')) { sceneFor(current(), false); legend3d(); if (E.kind === 'real') { var keep = E.vs.real; drawReal(); E.vs.real = keep; applyView(); } }          // (the realistic drawing's pictures are drawn for the theme)
  }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

  // ---------------- printing: the whole sheet on white ----------------
  function printSchematic() { fillPrint(); window.print(); }
  function fillPrint() {
    var box = $('ew-print'), m = E.model; if (!box || !m || !document.body.classList.contains('ew-on')) return false;
    var real = E.kind === 'real' && window.BoardWiringReal ? BoardWiringReal.markup(m, { theme: 'light', layoutOf: layoutModel, print: true }) : null;          // (the drawing in view; on white)
    box.innerHTML = real && real.svg ? real.svg : svgMarkup(m, E.L || layoutModel(m));
    document.body.classList.add('ew-printing');
    return true;
  }
  window.addEventListener('beforeprint', function () { if (document.body.classList.contains('ew-on') && E.model) fillPrint(); });
  window.addEventListener('afterprint', function () { document.body.classList.remove('ew-printing'); var b = $('ew-print'); if (b) b.innerHTML = ''; });

  // ---------------- the cards ----------------
  function tools(ctx, kinds) {          // the guide's own tools list where it has one (by what each tool is for), else plain names
    var list = ctx.tools || [], out = [];
    var want = [['solder', /soldering iron/i, 'Soldering iron'], ['solder', /solder wire|^solder\b/i, 'Solder'], ['flux', /flux/i, null], ['shrink', /heat gun/i, 'Heat gun'],
      ['shrink', /heat shrink/i, 'Heat shrink'], ['cut', /wire stripper/i, 'Wire stripper'], ['cut', /side cutter/i, 'Side cutter'], ['meter', /multimeter/i, 'Multimeter']];
    want.forEach(function (t) {
      if (!kinds.has(t[0])) return;
      var hit = list.find(function (x) { return t[1].test(x.item || ''); });
      if (hit) out.push(short(hit.item)); else if (t[2]) out.push(t[2]);
    });
    return Array.from(new Set(out));
  }
  function partner(m, w) {          // the wire of the other pole between the same two parts (W6 + and W7 −)
    var s = w.a.sign || w.b.sign; if (!s) return null;
    return m.wires.find(function (x) { return x !== w && (x.a.sign || x.b.sign) && (x.a.sign || x.b.sign) !== s && ((x.a.c === w.a.c && x.b.c === w.b.c) || (x.a.c === w.b.c && x.b.c === w.a.c)); }) || null;
  }
  function wireChecks(m, w) {
    var out = ['Continuity: ' + endName(m, w.a) + ' to ' + endName(m, w.b) + ' reads 0 Ω' + ((w.conductors || 1) > 1 ? ', on each of its ' + w.conductors + ' conductors' : '') + '.'];
    if (w.a.sign && w.b.sign) out.push('Polarity: ' + (w.a.sign === '+' ? '+' : '−') + ' to ' + (w.b.sign === '+' ? '+' : '−') + (w.colour ? ', ' + w.colour + ' wire' : '') + '.');
    var p = partner(m, w); if (p) out.push('No short: ' + w.id + ' to ' + p.id + ' reads open.');
    [w.a, w.b].forEach(function (e) { if (e.joint === 'plug') out.push('The ' + e.connector + ' at ' + endName(m, e) + ' is home: its latch holds.'); });
    [w.a, w.b].forEach(function (e) { var c = comp(m, e.c); if (c && c.kind === 'fuse' && /\bholder\b/i.test(c.name)) out.push('The ' + c.label + ' holder stays empty: its ' + (c.rating || '') + ' fuse goes in last, after all the wiring and before the meter check.'); });
    return out;
  }
  function offBoard(m, ctx) {          // (wires whose two ends are in-line parts this chapter fits itself, none the energy source: they can be made on the bench first)
    var here = new Set(), src = new Set(m.sources || []);
    ctx.section.ops.forEach(function (o) { if (o.wiring && o.wiring.kind === 'place') { var c = m.components.find(function (q) { return q.part === o.wiring.part || q.id === o.part; }); if (c && !src.has(c.id)) here.add(c.id); } });
    return m.wires.filter(function (w) { return !w.bench && here.has(w.a.c) && here.has(w.b.c); });
  }
  function where(m, ctx, w) {
    return w.bench ? 'on the bench, the source out of the board' : offBoard(m, ctx).indexOf(w) >= 0 ? 'on the bench first if you like: both its ends are in-line parts' : 'in the board';
  }
  function excerpt(m, ids, wids, cap) {
    var sub = { components: m.components.filter(function (c) { return ids.indexOf(c.id) >= 0; }), wires: m.wires.filter(function (w) { return wids.indexOf(w.id) >= 0; }), links: [], sources: m.sources, circuits: m.circuits, name: m.name };
    if (!sub.components.length) return '';
    var L = layoutModel(sub), svg = svgMarkup(sub, L, { excerpt: true });
    var lo = Infinity, hi = -Infinity; L.boxes.forEach(function (b) { lo = Math.min(lo, b.y); hi = Math.max(hi, b.y + b.h); });
    var right = 0; L.boxes.forEach(function (b) { right = Math.max(right, b.x + BW); });
    svg = svg.replace(/viewBox="[^"]*"/, 'viewBox="' + (LEFT - 8) + ' ' + (lo - 8) + ' ' + (right - LEFT + 16) + ' ' + (hi - lo + 16) + '"');
    return '<figure class="ew-xs">' + svg + '<figcaption>' + esc(cap) + '</figcaption></figure>';
  }
  function bound(m, ctx) {          // which step of the chapter this is, and where it is done
    var ops = ctx.section.ops, n = ctx.sub + 1;
    return 'Step ' + n + ' of ' + ops.length;
  }
  function overviewCard(m, ctx) {
    var secs = ctx.sections, i = ctx.index, before = null, after = null;
    for (var b = i - 1; b >= 0; b--) if (!secs[b].wiring) { before = b; break; }
    for (var a = i + 1; a < secs.length; a++) if (!secs[a].wiring) { after = a; break; }
    var f = fuses(m), ord = [];
    if (before != null) ord.push('after ' + (before + 1) + '. ' + secs[before].title);
    if (after != null) ord.push('before ' + (after + 1) + '. ' + secs[after].title);
    var h = '<h3>Wiring schematic</h3><p class="ew-sub">' + esc(m.name) + ' · ' + m.components.length + ' parts · ' + m.wires.length + ' wires · ' + f.length + ' fuse' + (f.length === 1 ? '' : 's') + '</p>' +
      '<ul class="ew-legend">' + (m.circuits || []).map(function (c) { return '<li><i class="k-' + c.kind + '"></i>' + esc(c.name) + ' · ' + c.wires.length + ' wire' + (c.wires.length === 1 ? '' : 's') + ': ' + esc(c.wires.join(', ')) + '</li>'; }).join('') + '</ul>' +
      (ord.length ? '<p>In the build: ' + esc(ord.join('; ')) + '. The steps follow the electrical order: every harness joint with the energy source out of the board, the source\'s own leads on the bench, the fuses, a meter check, the source connected last.</p>' : '') +
      (function () { var ob = offBoard(m, ctx), bench = m.wires.filter(function (w) { return w.bench; }); return (bench.length ? '<p>On the bench, the source out: ' + esc(bench.map(function (w) { return w.id; }).join(', ')) + ' (its own leads).</p>' : '') +
        (ob.length ? '<p>Can be made on the bench before their parts go in (both ends are in-line parts): ' + esc(ob.map(function (w) { return w.id + ' ' + comp(m, w.a.c).label + '–' + comp(m, w.b.c).label; }).join(', ')) + '.</p>' : ''); })() +
      (f.length ? '<h4>Fuses</h4><ul class="ew-comps">' + f.map(function (c) { return '<li data-ew-comp="' + esc(c.id) + '"><b>' + esc(c.label) + '</b>' + esc(c.rating || 'rating not stated') + ' · ' + esc(short(c.name)) + '</li>'; }).join('') + '</ul>' : '') +
      '<h4>Parts and their terminals</h4><ul class="ew-comps">' + m.components.map(function (c) {
        return '<li data-ew-comp="' + esc(c.id) + '" title="' + esc(c.name) + '"><b>' + esc(c.label) + '</b>' + esc(kindWord(c)) + (c.rating ? ' ' + esc(c.rating) : '') + ' · ' + esc(c.terminals.map(function (t) { return short(t.label) || t.id; }).join(', ')) + '</li>';
      }).join('') + '</ul>';
    if (m.gaps && m.gaps.length) h += '<details><summary>Not in the data (' + m.gaps.length + ')</summary><ul class="ew-gaps">' + m.gaps.map(function (g) { return '<li>' + esc(g) + '</li>'; }).join('') + '</ul></details>';
    return h;
  }
  function wireCard(m, ctx, w) {
    var op = ctx.op, A = comp(m, w.a.c), B = comp(m, w.b.c), c = circ(m, w.circuit), kinds = new Set(['cut', 'meter']);
    [w.a, w.b].forEach(function (e) { if (e.joint === 'solder' || e.joint === 'splice' || e.joint === 'spec') { kinds.add('solder'); kinds.add('shrink'); } if (e.joint === 'solder' && /cup/.test(e.connector || '')) kinds.add('flux'); });
    if (w.lead) kinds.delete('cut');
    var notes = (op.notes || []).filter(function (n) { return !/^Ends:/.test(n); }), cut = notes.filter(function (n) { return /^(Cut |A factory lead|Two leads|Its own lead)/.test(n); }), rest = notes.filter(function (n) { return cut.indexOf(n) < 0; });
    var make = cut.concat(w.make || [], rest), energy = ctx.energy || {};
    var h = '<h3>' + esc(w.id + ' · ' + endName(m, w.a) + ' → ' + endName(m, w.b)) + '</h3>' +
      '<p class="ew-sub">' + esc(bound(m, ctx) + ' · ' + c.name + ' · ' + where(m, ctx, w)) + '</p>';
    if (w.bench && energy.live) h += '<p class="ew-hold">' + esc(energy.live) + '</p>';
    var hold = op.hold || op.holdCue; if (hold) h += '<p class="ew-hold"><strong>Hold point.</strong> ' + esc(hold) + '</p>';
    h += '<dl class="ew-spec"><dt>Wire</dt><dd><i class="ew-sw" style="background:' + esc(w.hex) + '"></i>' + esc([w.colour, w.gauge, w.lead ? 'factory lead' : 'cut ' + mm(w.cutMm) + (w.routeMm != null ? ' (route ' + mm(w.routeMm) + ')' : '')].filter(Boolean).join(' · ')) + '</dd>' +
      '<dt>From</dt><dd>' + esc(A.label + ' ' + w.a.label) + ' · <b>' + esc(w.a.connector || JOINT_WORDS[w.a.joint] || 'not stated') + '</b></dd>' +
      '<dt>To</dt><dd>' + esc(B.label + ' ' + w.b.label) + ' · <b>' + esc(w.b.connector || JOINT_WORDS[w.b.joint] || 'not stated') + '</b></dd>' +
      (w.through ? '<dt>Piece</dt><dd>' + esc('one piece of ' + mm(w.through) + ' runs on through the next wire') + '</dd>' : '') + '</dl>';
    h += '<h4>Make it</h4><ol class="ew-steps">' + make.map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ol>';
    var tl = tools(ctx, kinds); if (tl.length) h += '<h4>Tools</h4><p class="ew-tools-row">' + esc(tl.join(' · ')) + '</p>';
    h += '<h4>Check before power</h4><ul class="ew-checks">' + wireChecks(m, w).map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ul>';
    h += excerpt(m, [w.a.c, w.b.c], [w.id], 'Schematic excerpt · ' + w.id);
    if (w.spec) h += '<details><summary>Its note</summary><p>' + esc(w.spec) + '</p></details>';
    return h;
  }
  function placeCard(m, ctx, c) {
    var op = ctx.op, wids = m.wires.filter(function (w) { return w.a.c === c.id || w.b.c === c.id; }).map(function (w) { return w.id; });
    var h = '<h3>' + esc(c.label + (c.rating ? ' · ' + c.rating : '') + ' · ' + kindWord(c)) + '</h3><p class="ew-sub">' + esc(bound(m, ctx)) + '</p>' +
      '<p>' + esc(op.text || op.caption || '') + '</p>' +
      '<dl class="ew-spec"><dt>Part</dt><dd>' + esc(c.name) + '</dd><dt>Terminals</dt><dd>' + esc(c.terminals.map(function (t) { return t.label; }).join(' · ')) + '</dd>' +
      (wids.length ? '<dt>Wires</dt><dd>' + esc(wids.join(', ')) + '</dd>' : '') + '</dl>';
    (op.notes || []).forEach(function (n) { if (n && n !== op.text) h += '<p>' + esc(n) + '</p>'; });
    return h + excerpt(m, [c.id], [], 'Schematic excerpt · ' + c.label);
  }
  function checkCard(m, ctx) {
    var op = ctx.op, h = '<h3>' + esc(op.action || 'Check') + '</h3><p class="ew-sub">' + esc(bound(m, ctx)) + '</p><p>' + esc(op.text || '') + '</p>';
    if (/\bmeter\b/i.test(op.text || '') || /\bmeter\b/i.test(op.action || '')) {
      var src = (m.sources || []).map(function (s) { return comp(m, s); }).filter(Boolean);
      var plugs = m.components.filter(function (c) { return c.kind === 'connector' && m.wires.some(function (w) { return src.some(function (s) { return (w.a.c === s.id && w.b.c === c.id) || (w.b.c === s.id && w.a.c === c.id); }); }); });
      var list = ['Continuity: every wire end to end, as each step\'s check.', 'Polarity: + to + at every connector and at the controller.'];
      plugs.forEach(function (p) { list.push('No short: + to − at the ' + p.label + ' harness half reads open.'); });
      if (fuses(m).length) list.push('The fuses go in after all the wiring and before this check; the source is connected last.');
      h += '<h4>Check before power</h4><ul class="ew-checks">' + list.map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ul>';
      h += '<h4>Tools</h4><p class="ew-tools-row">' + esc(tools(ctx, new Set(['meter'])).join(' · ') || 'Multimeter') + '</p>';
    }
    return h;
  }
  function noModelCard(ctx, why) {
    return '<h3>Wiring</h3><p class="ew-sub">' + esc(ctx.section.title) + '</p><p>' + esc(why) + ' The wiring steps are below.</p>';
  }

  // ---------------- the model: in the guide (a page built since 11 Dec), else the dashboard's from the same solve ----------------
  var served = new Map();          // source -> {state: 'loading'|'ok'|'none', model, why}
  function modelFor(ctx) {
    var w = ctx.wiring; if (!w) return { model: null, why: 'This guide has no wiring data.' };
    if (w.electrical) return { model: w.electrical };
    var src = String(w.source || ''), got = served.get(src + '|' + w.tag);
    if (got && got.state === 'ok') { got.byKey = got.byKey || {}; return { model: got.byKey[ctx.key] || (got.byKey[ctx.key] = fitted(got.model, ctx)) }; }
    if (got) return got;
    if (!/^out\/wiring\/[\w-]+$/.test(src) || !/^https?:$/.test(location.protocol)) return { model: null, why: 'This guide was made before its electrical model: the schematic needs it made again.' };
    var rec = { state: 'loading', why: 'Loading the schematic from the wiring solve…' }; served.set(src + '|' + w.tag, rec);
    fetch('/api/wiring/electrical?' + new URLSearchParams({ source: src, tag: w.tag || '' })).then(function (r) { return r.ok ? r.json() : null; }).then(function (m) {
      if (m && sameSolve(m, w)) { rec.state = 'ok'; rec.model = m; }
      else { rec.state = 'none'; rec.why = m ? 'The wiring was solved again after this page was built: its schematic shows with the page built again.' : 'No wiring solve to draw the schematic from.'; }
    }).catch(function () { rec.state = 'none'; rec.why = 'The schematic could not be loaded.'; }).then(function () { if (E.ctx && E.ctx.wiring === w && document.body.classList.contains('ew-on')) step(E.ctx, true); });
    return rec;
  }
  function sameSolve(m, w) {          // (every wire the page drew starts and ends where this solve's route does)
    var drawn = w.wires || {}, ids = Object.keys(drawn).map(function (k) { return drawn[k].id; }).sort(), mine = m.wires.map(function (x) { return x.id; }).sort();
    if (ids.join() !== mine.join()) return false;
    return m.wires.every(function (x) {
      var d = drawn[x.part], p = d && d.pts; if (!p || !x.route || p.length < 6) return false;
      var a = p.slice(0, 3), b = p.slice(-3);
      return Math.hypot(a[0] - x.route[0][0], a[1] - x.route[0][1], a[2] - x.route[0][2]) < .05 && Math.hypot(b[0] - x.route[1][0], b[1] - x.route[1][1], b[2] - x.route[1][2]) < .05;
    });
  }
  function fitted(m, ctx) {          // (a served model: this page's 3D ids, its CAD wire solids, its energy source and bench work)
    var has = function (id) { return window.BoardViewer && BoardViewer.has(id); }, tag = ctx.wiring.tag || m.tag;
    var cad = ((window.BOARD && BOARD.parts && BOARD.parts.parts) || []).filter(function (p) { return p.bom === 'wiring'; });
    var copy = JSON.parse(JSON.stringify(m));
    copy.components.forEach(function (c) { c.part = has(c.id) ? c.id : 'wiring:' + tag + ':' + c.id; });
    copy.wires.forEach(function (x) {
      var byName = cad.find(function (p) { return String(p.name || '').replace(/\s+/g, ' ').toLowerCase() === x.name.replace(/\s+/g, ' ').toLowerCase(); });
      x.cad = cad.some(function (p) { return p.id === 'w_' + x.id; }) ? 'w_' + x.id : byName ? byName.id : null;
    });
    var src = ctx.energy && ctx.energy.source;
    if (src && src.length) {
      copy.sources = src.filter(function (s) { return copy.components.some(function (c) { return c.id === s; }); });
      copy.wires.forEach(function (x) { x.bench = src.indexOf(x.a.c) >= 0 || src.indexOf(x.b.c) >= 0; });
    }
    return copy;
  }

  // ---------------- the wiring chapter's step list ----------------
  function stepOptions(m, ctx) {
    var sel = $('as-sub'); if (!sel) return;
    Array.from(sel.options).forEach(function (o) {
      var i = +o.value; if (i < 0) { o.textContent = 'Schematic'; return; }
      var op = ctx.section.ops[i], w = op && op.wiring && op.wiring.kind === 'wire' && m && wireOf(m, op);
      o.textContent = (i + 1) + ' / ' + ctx.section.ops.length + ' · ' + (w ? w.id + ' · ' + endName(m, w.a) + ' → ' + endName(m, w.b) : (op.action || op.text || ''));
    });
  }
  function wireOf(m, op) { var id = op.wiring && op.wiring.wire; return m.wires.find(function (w) { return w.part === id; }) || null; }
  function legend3d() {
    var el = $('ew-legend3d'), m = E.model; if (!el) return;
    el.innerHTML = m ? (m.circuits || []).map(function (c) { return '<span><i style="background:' + PAL[theme()][c.kind] + '"></i>' + esc(c.name) + '</span>'; }).join('') : '';
  }

  function step(ctx, late) {          // (late: a model that arrived after the guide drew this step: the 3D frames now)
    E.ctx = ctx;
    if (!ensureUI()) return;
    var wiring = !!ctx.section.wiring;          // (the wiring chapter: the schematic and the electrical steps)
    document.body.classList.toggle('ew-on', wiring);
    applyDock();          // (12 Dec: the dock's side and height, and what it covers of the 3D view, before the guide frames this step)
    if (!wiring) {
      E.model = null; E.sel = null; E.stepSel = null;
      requestAnimationFrame(function () { if (window.BoardViewer && BoardViewer.redraw) BoardViewer.redraw(); });
      return;
    }
    var got = modelFor(ctx), m = got.model || null;
    if (E.key !== ctx.key || E.model !== m) { E.sel = null; E.vs = { schematic: { view: null, mode: 'fit' }, real: { view: null, mode: 'fit' } }; }
    E.key = ctx.key; E.model = m;
    stepOptions(m, ctx);
    var x = $('as-extra'); if (x) x.querySelectorAll('details').forEach(function (d) { var s = d.querySelector('summary'); if (s && s.textContent === 'Step details') d.remove(); });
    var op = ctx.op, kind = op.wiring && op.wiring.kind, content = $('as-content');
    E.stepSel = null;
    if (!m) {
      if (!content.querySelector('.ew-none')) content.innerHTML = '<div class="ew-none">' + noModelCard(ctx, got.why) + '</div>' + content.innerHTML;
      else content.querySelector('.ew-none').innerHTML = noModelCard(ctx, got.why);
      $('ew-pane').innerHTML = $('ew-real').innerHTML = '<p class="ew-empty">' + esc(got.why) + '</p>'; E.svgKey = E.realKey = null; info(); legend3d();
      return;
    }
    if (kind === 'wire') {
      var w = wireOf(m, op);
      if (w) {
        E.stepSel = { wire: w.id };
        if (op.wiring.terminations && op.wiring.terminations.every(function (t) { return t === 'terminal'; })) {
          var a = op.wiring.ends && op.wiring.ends[0] && op.wiring.ends[0].part === comp(m, w.a.c).part ? w.a : w.b, b = a === w.a ? w.b : w.a;
          op.wiring.terminations = [a.connector || JOINT_WORDS[a.joint] || 'not stated', b.connector || JOINT_WORDS[b.joint] || 'not stated'];          // (the close-up's caption names the real end)
        }
        content.innerHTML = wireCard(m, ctx, w);
      }
    } else if (kind === 'place') {
      var c = m.components.find(function (q) { return q.part === op.wiring.part || q.id === op.part; });
      if (c) { E.stepSel = { comp: c.id }; content.innerHTML = placeCard(m, ctx, c); }
    } else if (kind === 'check') content.innerHTML = checkCard(m, ctx);
    else if (ctx.sub < 0) content.innerHTML = overviewCard(m, ctx);
    if (E.svgKey !== ctx.key + '|' + (m.key || '') || !$('ew-pane').querySelector('svg')) {
      E.L = layoutModel(m);
      $('ew-pane').innerHTML = svgMarkup(m, E.L);
      E.svgKey = ctx.key + '|' + (m.key || '');
      E.vs.schematic = { view: null, mode: 'fit' };
    }
    if (E.kind === 'real') drawReal();
    E.sel = null;          // (a new step: its own wire or part is what is picked, in both drawings)
    E.vs.schematic.mode = E.vs.real.mode = E.stepSel ? 'focus' : 'fit';
    legend3d();
    paintSel();
    sceneFor(current(), !!late);
    requestAnimationFrame(function () { autoView(); if (window.BoardViewer && BoardViewer.redraw) BoardViewer.redraw(); });
    content.querySelectorAll('[data-ew-comp]').forEach(function (li) { li.addEventListener('click', function () { pick({ comp: li.dataset.ewComp }, 'card'); }); });
  }

  window.BoardWiring = {
    step: step,
    model: function () { return E.model; },
    layout: function () { return E.L; },
    picked: function () { return current(); },
    pick: function (sel) { pick(sel, 'schematic'); },
    view: function () { var v = VS(); return v.view ? { k: v.view.k, cx: v.view.cx, cy: v.view.cy, fit: fitK(), mode: v.mode, kind: E.kind } : null; },
    kind: function () { return E.kind; }, setKind: function (k) { setKind(k, true); },          // (12 Dec: SCHEMATIC | REALISTIC)
    dock: function () { var d = $('ew-dock'); return d ? { side: desk() ? DK.side : 'panel', height: Math.round(d.getBoundingClientRect().height), kept: { side: DK.side, frac: DK.frac, phone: DK.phone } } : null; },
    layoutOf: layoutModel, markup: svgMarkup
  };
})();
