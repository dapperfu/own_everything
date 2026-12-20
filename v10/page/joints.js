// joints.js — the joint model in the page: the twin of v10/work/joint_model.py (its record format is documented there), with no DOM.
// From a page's kin (joints, positions, motions, springs, base): every joint's value (followers from their leaders, rests from what they
// rest on), each link's 4 x 4 matrix by forward kinematics, the first unmet need of a row, a named position's values, a motion's values at
// a time, and the floor rule. Matrices are column-major, as review8.js keeps them (M[column * 4 + row]); the work is done in double
// precision and pose() hands out Float32Array matrices, as the page draws them (opts.exact: Float64Array, for the checks).
// A classic script: it sets globalThis.Joints once, and module.exports where there is one. In node, the ES module
// v10/study/joints_twin.mjs imports it (node loads it as CommonJS, so the default import is its module.exports) for
// v10/study/check_board_joints.py, which compares its poses with the Python model's. Not used by the page yet.
(function () {
  'use strict';
  if (globalThis.Joints) return;
  var NEED_TOL = 1e-3;          // (mm or degrees: a need is met this close to its value)
  var FLOOR_TOL = 0.005;          // (degrees or mm a floor joint moves before the floor rule lifts: the board's swing is half its fold, lifted past 0.01 degrees)

  // ---- matrices (column-major 4 x 4) ----
  function ident() { var M = new Float64Array(16); M[0] = M[5] = M[10] = M[15] = 1; return M; }
  function mul(a, b) {
    var o = new Float64Array(16);
    for (var c = 0; c < 4; c++) for (var r = 0; r < 4; r++) { var s = 0; for (var k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k]; o[c * 4 + r] = s; }
    return o;
  }
  function apply(M, p) { return [0, 1, 2].map(function (r) { return M[r] * p[0] + M[4 + r] * p[1] + M[8 + r] * p[2] + M[12 + r]; }); }
  function unit(u) { var n = Math.hypot(u[0], u[1], u[2]); return [u[0] / n, u[1] / n, u[2] / n]; }
  function fromRows(R, t) {          // (a 3 x 3 given by rows, then a translation)
    var M = ident();
    for (var r = 0; r < 3; r++) { for (var c = 0; c < 3; c++) M[c * 4 + r] = R[r][c]; M[12 + r] = t[r]; }
    return M;
  }
  function rotAxis(p, u, deg) {          // (rotates by deg, right-hand rule, and holds the line p + t * u still)
    var v = unit(u), x = v[0], y = v[1], z = v[2], a = deg * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), d = 1 - c;
    var R = [[c + x * x * d, x * y * d - z * s, x * z * d + y * s], [y * x * d + z * s, c + y * y * d, y * z * d - x * s], [z * x * d - y * s, z * y * d + x * s, c + z * z * d]];
    return fromRows(R, [0, 1, 2].map(function (i) { return p[i] - (R[i][0] * p[0] + R[i][1] * p[1] + R[i][2] * p[2]); }));
  }
  function trans(u, mm) { var v = unit(u), M = ident(); M[12] = v[0] * mm; M[13] = v[1] * mm; M[14] = v[2] * mm; return M; }
  function inv(M) {          // (inverse of [R t] with R orthonormal: R^T, and -R^T t as the new translation)
    var R = [[M[0], M[1], M[2]], [M[4], M[5], M[6]], [M[8], M[9], M[10]]];
    return fromRows(R, [0, 1, 2].map(function (i) { return -(R[i][0] * M[12] + R[i][1] * M[13] + R[i][2] * M[14]); }));
  }
  function stretch(p, a, b) {          // (a spring drawn from p along a, turned and stretched to end at p + b)
    var la = Math.hypot(a[0], a[1], a[2]), lb = Math.hypot(b[0], b[1], b[2]), u = a.map(function (x) { return x / la; }), v = b.map(function (x) { return x / lb; });
    var k = lb / la - 1, S = [0, 1, 2].map(function (i) { return [0, 1, 2].map(function (j) { return (i === j ? 1 : 0) + k * u[i] * u[j]; }); });
    var w = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], sn = Math.hypot(w[0], w[1], w[2]);
    var R = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
    if (sn >= 1e-12) { var T = rotAxis([0, 0, 0], w, Math.atan2(sn, u[0] * v[0] + u[1] * v[1] + u[2] * v[2]) * 180 / Math.PI); R = [[T[0], T[4], T[8]], [T[1], T[5], T[9]], [T[2], T[6], T[10]]]; }
    var RS = [0, 1, 2].map(function (i) { return [0, 1, 2].map(function (j) { return R[i][0] * S[0][j] + R[i][1] * S[1][j] + R[i][2] * S[2][j]; }); });
    return fromRows(RS, [0, 1, 2].map(function (i) { return p[i] - (RS[i][0] * p[0] + RS[i][1] * p[1] + RS[i][2] * p[2]); }));
  }
  function tableAt(t, x) {          // (linear between the table's points, held at its ends)
    if (x <= t[0][0]) return t[0][1];
    if (x >= t[t.length - 1][0]) return t[t.length - 1][1];
    var lo = 0, hi = t.length - 1;
    while (hi - lo > 1) { var mid = (lo + hi) >> 1; if (t[mid][0] <= x) lo = mid; else hi = mid; }
    return t[lo][1] + (t[hi][1] - t[lo][1]) * (x - t[lo][0]) / (t[hi][0] - t[lo][0]);
  }
  function motionOf(j, amount) {
    if (j.type === 'revolute' || j.type === 'continuous') return rotAxis(j.origin, j.axis, amount);
    if (j.type === 'prismatic') return trans(j.axis, amount);
    return ident();
  }
  function home(j) { return j.home || 0; }
  function kids(j) { return Array.isArray(j.child) ? j.child : [j.child]; }

  // ---- the model ----
  function model(kin) {          // (kin: {joints, positions, motions, springs, base}; the Python side validates the documents it writes)
    var joints = (kin && kin.joints) || [], byId = {}, owner = {}, order = [], state = {};
    joints.forEach(function (j) { byId[j.id] = j; kids(j).forEach(function (c) { owner[c] = j; }); });
    function visit(id) {          // (a followed or rested-on joint before the joints that use it)
      if (state[id] === 2) return;
      if (state[id] === 1) throw new Error('joints follow or rest on each other in a loop: ' + id);
      state[id] = 1;
      [byId[id].follows, byId[id].rests].forEach(function (d) { if (d) visit(d.joint); });
      state[id] = 2; order.push(id);
    }
    joints.forEach(function (j) { visit(j.id); });
    return {joints: joints, byId: byId, owner: owner, order: order, rows: joints.filter(function (j) { return !j.follows && j.type !== 'fixed'; }),
            positions: (kin && kin.positions) || [], motions: (kin && kin.motions) || [], springs: (kin && kin.springs) || [], base: (kin && kin.base) || null};
  }
  function values(m, given) {          // (every joint's value: the given ones, others at home; then followers; then rests: the higher value)
    given = given || {}; var out = {};
    m.order.forEach(function (id) {
      var j = m.byId[id], f = j.follows, v;
      if (f) { var lead = out[f.joint]; v = f.table ? tableAt(f.table, lead) : home(j) + f.ratio * (lead - home(m.byId[f.joint])); }
      else v = id in given ? given[id] : home(j);
      if (j.rests) v = Math.max(v, tableAt(j.rests.table, out[j.rests.joint]));
      out[id] = v;
    });
    return out;
  }
  function pose(m, given, opts) {          // ({link: matrix}: a child is its parent times the joint's own motion; springs stretched between their ends)
    var vals = values(m, given), B = {};
    function link(name, depth) {
      if (B[name]) return B[name];
      if ((depth || 0) > 64) throw new Error('the joints form a loop at link ' + name);
      var j = m.owner[name];
      B[name] = j ? mul(link(j.parent, (depth || 0) + 1), motionOf(j, vals[j.id] - home(j))) : ident();
      return B[name];
    }
    m.joints.forEach(function (j) { link(j.parent); kids(j).forEach(function (c) { link(c); }); });
    m.springs.forEach(function (s) {
      var base = link(s.from.link), end = apply(mul(inv(base), link(s.to.link)), s.to.point), p = s.from.point;
      B[s.link] = mul(base, stretch(p, [0, 1, 2].map(function (i) { return s.to.point[i] - p[i]; }), [0, 1, 2].map(function (i) { return end[i] - p[i]; })));
    });
    if (opts && opts.exact) return B;
    var out = {}; for (var k in B) out[k] = Float32Array.from(B[k]); return out;
  }
  function blocked(m, id, given) {          // (null when the row can move with these set values, else the first unmet need's hint)
    given = given || {}; var needs = m.byId[id].needs || [];
    for (var i = 0; i < needs.length; i++) {
      var n = needs[i], other = m.byId[n.joint], v = n.joint in given ? given[n.joint] : home(other), at = Array.isArray(n.at) ? n.at : [n.at];
      if (!at.some(function (t) { return Math.abs(v - t) <= NEED_TOL; })) return n.hint || other.name || n.joint;
    }
    return null;
  }
  function position(m, id) {          // (a named position's set values; joints it does not name are at home)
    var p = m.positions.find(function (x) { return x.id === id; });
    return p ? Object.assign({}, p.joints) : null;
  }
  function keyValues(m, key) { return key.position !== undefined ? position(m, key.position) : Object.assign({}, key.joints || {}); }
  function at(m, motion, t) {          // (a motion's set values at time t: linear between its keys, held before the first and after the last)
    var mo = typeof motion === 'string' ? m.motions.find(function (x) { return x.id === motion; }) : motion, keys = mo.keys;
    if (t <= keys[0].t) return keyValues(m, keys[0]);
    if (t >= keys[keys.length - 1].t) return keyValues(m, keys[keys.length - 1]);
    var i = 0; while (keys[i + 1].t <= t) i++;
    var f = (t - keys[i].t) / (keys[i + 1].t - keys[i].t), a = keyValues(m, keys[i]), b = keyValues(m, keys[i + 1]), out = {};
    Object.keys(Object.assign({}, a, b)).forEach(function (k) {
      var h = home(m.byId[k]), x = k in a ? a[k] : h, y = k in b ? b[k] : h; out[k] = x + f * (y - x);
    });
    return out;
  }
  function floorLift(m, given, B, parts) {          // (kin.base: while a joint hung from a root link is away from home, lift along up until the lowest
    var base = m.base;                              //  point touches the floor; a round link counts by its rim; parts named in skip do not count;
    if (!base || !base.floor) return 0;             //  never pushed down. parts: [{body, lo, hi, small, bom}], each box in its body's frame)
    var vals = values(m, given), moved = m.joints.some(function (j) { return !m.owner[j.parent] && Math.abs(vals[j.id] - home(j)) > FLOOR_TOL; });
    if (!moved) return 0;
    var up = unit(base.up || [0, 1, 0]), skip = base.skip || [], round = {}, lo = Infinity;
    (base.round || []).forEach(function (r) { round[r.link] = r; });
    function height(p) { return p[0] * up[0] + p[1] * up[1] + p[2] * up[2]; }
    parts.forEach(function (p) {
      if ((p.small && skip.indexOf('small') >= 0) || skip.indexOf(p.bom) >= 0) return;
      var M = B[p.body]; if (!M) return;
      if (round[p.body]) { lo = Math.min(lo, height(apply(M, round[p.body].centre)) - round[p.body].radius); return; }
      for (var i = 0; i < 8; i++) lo = Math.min(lo, height(apply(M, [(i & 1 ? p.hi : p.lo)[0], (i & 2 ? p.hi : p.lo)[1], (i & 4 ? p.hi : p.lo)[2]])));
    });
    return lo < 0 ? -lo : 0;
  }

  var api = {NEED_TOL: NEED_TOL, ident: ident, mul: mul, apply: apply, rotAxis: rotAxis, trans: trans, inv: inv, stretch: stretch, tableAt: tableAt,
             model: model, values: values, pose: pose, blocked: blocked, position: position, at: at, floorLift: floorLift};
  globalThis.Joints = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
