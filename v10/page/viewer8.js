/* viewer8.js — offline WebGL viewer for FOLDING_BOARD_V9_MANUAL.html. Plain WebGL 1, no libraries.
   Geometry = the CadQuery/OCCT B-rep model, tessellated by model/export8.py (quantised, gzip, base64 in the page).
   Motion = positions worked out by model/kin8.py (page/build8.py saves them), the same ones the clash check ran: nothing here moves a part by itself. */
(function () {
  'use strict';
  var DATA = window.BOARD, K = DATA.kin, D = Math.PI / 180;
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  // ---------------- theme (white default, persisted toggle, no OS auto-follow) ----------------
  var THEME_KEY = 'folding-board-theme';
  var theme = document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
  function applyTheme() {
    document.documentElement.setAttribute('data-theme', theme);
    $('theme').textContent = theme === 'dark' ? 'LIGHT MODE' : 'DARK MODE';
    $('theme').setAttribute('aria-pressed', theme === 'dark' ? 'true' : 'false');
    if (window.Charts) window.Charts.render();
    dirty();
  }
  $('theme').addEventListener('click', function () {
    theme = theme === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem(THEME_KEY, theme); } catch (e) { /* storage blocked: this visit only */ }
    applyTheme();
  });
  var SRC = { REUSE: { light: [0.11, 0.55, 0.32], dark: [0.27, 0.74, 0.47] }, MAKE: { light: [0.13, 0.4, 0.86], dark: [0.4, 0.6, 1.0] }, BUY: { light: [0.92, 0.44, 0.1], dark: [1.0, 0.58, 0.25] } };
  var PAL = {
    light: { bg: [0.957, 0.96, 0.965], minor: [0.89, 0.895, 0.9], major: [0.8, 0.81, 0.82], sky: [1, 1, 1], ground: [0.6, 0.59, 0.57], hi: [1.0, 0.8, 0.08], edge: [0.08, 0.085, 0.09], edgeA: 0.55, shadow: [0, 0, 0, 0.10] },
    dark: { bg: [0.085, 0.09, 0.098], minor: [0.14, 0.145, 0.155], major: [0.21, 0.22, 0.235], sky: [0.86, 0.88, 0.92], ground: [0.26, 0.26, 0.28], hi: [1.0, 0.8, 0.2], edge: [0.0, 0.0, 0.0], edgeA: 0.7, shadow: [0, 0, 0, 0.4] }
  };

  // ---------------- kinematics (model/kinematics.py) ----------------
  function rotAxis(p, u, ang) {
    var l = Math.hypot(u[0], u[1], u[2]), x = u[0] / l, y = u[1] / l, z = u[2] / l, a = ang * D, c = Math.cos(a), s = Math.sin(a), t = 1 - c;
    var R = [c + x * x * t, x * y * t - z * s, x * z * t + y * s, y * x * t + z * s, c + y * y * t, y * z * t - x * s, z * x * t - y * s, z * y * t + x * s, c + z * z * t];
    var M = new Float32Array(16);   // column-major
    M[0] = R[0]; M[1] = R[3]; M[2] = R[6]; M[4] = R[1]; M[5] = R[4]; M[6] = R[7]; M[8] = R[2]; M[9] = R[5]; M[10] = R[8]; M[15] = 1;
    M[12] = p[0] - (R[0] * p[0] + R[1] * p[1] + R[2] * p[2]); M[13] = p[1] - (R[3] * p[0] + R[4] * p[1] + R[5] * p[2]); M[14] = p[2] - (R[6] * p[0] + R[7] * p[1] + R[8] * p[2]);
    return M;
  }
  function trans(x, y, z) { var M = ident(); M[12] = x; M[13] = y; M[14] = z; return M; }
  function ident() { var M = new Float32Array(16); M[0] = M[5] = M[10] = M[15] = 1; return M; }
  function mul(a, b) { var o = new Float32Array(16); for (var i = 0; i < 4; i++) for (var j = 0; j < 4; j++) { var s = 0; for (var k = 0; k < 4; k++) s += a[k * 4 + j] * b[i * 4 + k]; o[i * 4 + j] = s; } return o; }
  // ---------------- baked positions (model/kin8.py) ----------------
  var NB = K.bodies.length;
  function frames(b64) { return new Float32Array(b64ToBytes(b64).buffer); }
  function b64ToBytes(t) { var bin = atob(t), u = new Uint8Array(bin.length); for (var i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return u; }
  var SEQ = frames(K.seq), STEER = frames(K.steer);            // per frame and body: 12 numbers, the 3 x 4 matrix by columns
  function blend(F, x) {                                        // x: a frame number, between two frames their mix (they are close: 2 to 3 degrees)
    var n = F.length / (12 * NB), a = Math.max(0, Math.min(n - 1, Math.floor(x))), b = Math.min(n - 1, a + 1), f = Math.max(0, Math.min(1, x - a)), out = {};
    for (var k = 0; k < NB; k++) {
      var M = new Float32Array(16), pa = (a * NB + k) * 12, pb = (b * NB + k) * 12;
      for (var c = 0; c < 4; c++) for (var r = 0; r < 3; r++) { var i = c * 3 + r; M[c * 4 + r] = F[pa + i] * (1 - f) + F[pb + i] * f; }
      M[15] = 1; out[K.bodies[k]] = M;
    }
    return out;
  }
  function poses(s) {
    var B = s.frame !== undefined ? blend(SEQ, s.frame) : blend(STEER, ((s.steer || 0) - K.steerFrom) / K.steerStep);
    var World = mul(rotAxis([0, 0, 0], [1, 0, 0], s.lean || 0), rotAxis([K.XH, K.Y0, 0], [0, 0, 1], (s.fold || 0) / 2));   // lifted by the grip: both halves swing
    World = mul(World, rotAxis([0, K.Y0, 0], [0, 0, 1], K.LEAN.tilt * (s.tilt || 0)));                                     // folded: leaned back onto its feet (about the rear axle)
    for (var k in B) B[k] = mul(World, B[k]);
    return B;
  }

  // ---------------- sequence: riding, folding, standing, opening again ----------------
  var STEPS = K.steps;                                                                                                       // {key, from, n: frames}
  var NSTEP = STEPS.length - 1;
  function seqState(t) {                         // t in [0, NSTEP]: step i runs from its state to the next one's
    var i = Math.max(0, Math.min(NSTEP - 1, Math.floor(t))), f = Math.max(0, Math.min(1, t - i)), S = STEPS[i + 1];
    f = f * f * (3 - 2 * f);
    var x = S.from + f * (S.n - 1), a = Math.floor(x), b = Math.min(a + 1, S.from + S.n - 1), g = x - a, mix = function (v) { return v[a] * (1 - g) + v[b] * g; };
    return { frame: x, fold: mix(K.fold), tilt: mix(K.tilt) };
  }

  // ---------------- GL ----------------
  var cv = $('cv');
  var gl = cv.getContext('webgl', { antialias: true, preserveDrawingBuffer: true });
  if (!gl) { $('nogl').hidden = false; return; }
  var uintExt = gl.getExtension('OES_element_index_uint');
  var VS = [
    'attribute vec3 aP; attribute vec3 aN; attribute float aS;',
    'uniform mat4 uVP; uniform mat4 uM; uniform float uQ; uniform float uShadow; uniform vec3 uL;',
    'varying vec3 vN; varying vec3 vW; varying float vS;',
    'void main(){ vec3 p = (uM * vec4(aP * uQ, 1.0)).xyz;',
    '  if (uShadow > 0.5) { p.x -= p.y * uL.x / uL.y; p.z -= p.y * uL.z / uL.y; p.y = 0.3; }',
    '  vN = (uM * vec4(aN, 0.0)).xyz; vW = p; vS = aS; gl_Position = uVP * vec4(p, 1.0); }'
  ].join('\n');
  var FS = [
    'precision highp float;',
    'varying vec3 vN; varying vec3 vW; varying float vS;',
    'uniform vec3 uColor; uniform float uAlpha; uniform vec3 uEye; uniform vec3 uL; uniform float uShadow; uniform vec4 uShadowCol;',
    'uniform float uHi; uniform vec3 uHiCol; uniform vec3 uSky; uniform vec3 uGround; uniform float uUnlit; uniform float uSpec; uniform float uStress;',
    'vec3 ramp(float t){ t = clamp(t, 0.0, 1.0);',
    '  vec3 c0 = vec3(0.17,0.36,0.75), c1 = vec3(0.16,0.66,0.62), c2 = vec3(0.62,0.80,0.24), c3 = vec3(0.98,0.73,0.12), c4 = vec3(0.86,0.20,0.14);',
    '  if (t < 0.25) return mix(c0, c1, t / 0.25); if (t < 0.5) return mix(c1, c2, (t - 0.25) / 0.25); if (t < 0.75) return mix(c2, c3, (t - 0.5) / 0.25); return mix(c3, c4, (t - 0.75) / 0.25); }',
    'void main(){',
    '  if (uShadow > 0.5) { gl_FragColor = uShadowCol; return; }',
    '  if (uUnlit > 0.5) { gl_FragColor = vec4(uColor, uAlpha); return; }',
    '  vec3 N = normalize(vN); if (!gl_FrontFacing) N = -N;',
    '  vec3 V = normalize(uEye - vW); vec3 L = normalize(uL); vec3 L2 = normalize(vec3(-0.6, 0.35, -0.5));',
    '  float k = max(dot(N, L), 0.0); float f = max(dot(N, L2), 0.0);',
    '  vec3 hemi = mix(uGround, uSky, 0.5 + 0.5 * N.y);',
    '  float sp = pow(max(dot(N, normalize(L + V)), 0.0), 40.0) * uSpec;',
    '  vec3 base = uStress > 0.5 ? ramp(vS) : uColor;',
    '  vec3 c = base * (hemi * 0.5 + k * 0.6 + f * 0.22) + vec3(sp);',
    '  if (uHi > 0.5) c = mix(c, uHiCol, 0.45);',
    '  gl_FragColor = vec4(c, uAlpha); }'
  ].join('\n');
  var FS_PICK = 'precision mediump float; uniform vec3 uPick; void main(){ gl_FragColor = vec4(uPick, 1.0); }';
  function shader(type, src) { var s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; }
  function program(vs, fs) {
    var p = gl.createProgram();
    gl.attachShader(p, shader(gl.VERTEX_SHADER, vs)); gl.attachShader(p, shader(gl.FRAGMENT_SHADER, fs));
    gl.bindAttribLocation(p, 0, 'aP'); gl.bindAttribLocation(p, 1, 'aN'); gl.bindAttribLocation(p, 2, 'aS'); gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    var u = {}, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
    for (var i = 0; i < n; i++) { var info = gl.getActiveUniform(p, i); u[info.name] = gl.getUniformLocation(p, info.name); }
    return { p: p, u: u };
  }
  var PR = program(VS, FS), PK = program(VS, FS_PICK);

  // ---------------- mesh blob ----------------
  var BLOB = null, QS = DATA.parts.qs;
  function gpuMesh(rec) {
    var o = rec.off, nv = rec.nv, nt = rec.nt;
    var pos = new Int16Array(BLOB, o, nv * 3); o += nv * 6; o += (4 - o % 4) % 4;
    var nrm = new Int8Array(BLOB, o, nv * 3); o += nv * 3; o += (4 - o % 4) % 4;
    var idx = rec.big ? new Uint32Array(BLOB, o, nt * 3) : new Uint16Array(BLOB, o, nt * 3); o += nt * 3 * (rec.big ? 4 : 2); o += (4 - o % 4) % 4;
    var ec = new Uint16Array(BLOB, o, rec.ne); o += rec.ne * 2; o += (4 - o % 4) % 4;
    var ep = new Int16Array(BLOB, o, rec.nep * 3);
    var g = { nv: nv, nt: nt, big: rec.big, pos: pos, idx: idx };            // pos / idx kept (views on the blob) for the measuring ray cast
    g.vb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.vb); gl.bufferData(gl.ARRAY_BUFFER, pos, gl.STATIC_DRAW);
    g.nb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.nb); gl.bufferData(gl.ARRAY_BUFFER, nrm, gl.STATIC_DRAW);
    if (rec.big && !uintExt) return null;
    g.ib = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, g.ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, idx, gl.STATIC_DRAW);
    // feature edges -> GL_LINES pairs
    var nseg = 0, k; for (k = 0; k < ec.length; k++) nseg += Math.max(0, ec[k] - 1);
    if (nseg) {
      var lp = new Int16Array(nseg * 6), w = 0, r = 0;
      for (k = 0; k < ec.length; k++) {
        for (var j = 0; j < ec[k] - 1; j++) { for (var d = 0; d < 6; d++) lp[w++] = ep[(r + j) * 3 + d]; }
        r += ec[k];
      }
      g.eb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.eb); gl.bufferData(gl.ARRAY_BUFFER, lp, gl.STATIC_DRAW); g.ne = nseg * 2;
    }
    // bounds (for fitting the camera)
    var lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
    for (k = 0; k < nv; k += 7) for (d = 0; d < 3; d++) { var v = pos[k * 3 + d] * QS; if (v < lo[d]) lo[d] = v; if (v > hi[d]) hi[d] = v; }
    g.lo = lo; g.hi = hi;
    return g;
  }
  function drawStress(sm) {
    var U = PR.u;
    gl.uniform1f(U.uStress, 1); gl.uniform1f(U.uHi, 0); gl.uniform1f(U.uSpec, 0.15);
    bindMesh(sm); gl.bindBuffer(gl.ARRAY_BUFFER, sm.sb); gl.enableVertexAttribArray(2); gl.vertexAttribPointer(2, 1, gl.UNSIGNED_BYTE, true, 1, 0);
    gl.drawElements(gl.TRIANGLES, sm.nt * 3, gl.UNSIGNED_INT, 0);
    gl.disableVertexAttribArray(2); gl.vertexAttrib1f(2, 0); gl.uniform1f(U.uStress, 0);
  }
  function bindMesh(g) {
    gl.bindBuffer(gl.ARRAY_BUFFER, g.vb); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.SHORT, false, 6, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, g.nb); gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.BYTE, true, 3, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, g.ib);
  }
  function drawTris(g) { bindMesh(g); gl.drawElements(gl.TRIANGLES, g.nt * 3, g.big ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT, 0); }
  function drawEdges(g) {
    if (!g.eb) return;
    gl.bindBuffer(gl.ARRAY_BUFFER, g.eb); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.SHORT, false, 6, 0);
    gl.disableVertexAttribArray(1); gl.vertexAttrib3f(1, 0, 1, 0);
    gl.drawArrays(gl.LINES, 0, g.ne);
  }

  // ---------------- stress maps (model/fea_run.py) ----------------
  var SMAP = {};
  function gpuStress(rec, buf) {
    var o = rec.off, nv = rec.nv, nt = rec.nt;
    var pos = new Int16Array(buf, o, nv * 3); o += nv * 6; o += (4 - o % 4) % 4;
    var s8 = new Uint8Array(buf, o, nv); o += nv; o += (4 - o % 4) % 4;
    var idx = new Uint32Array(buf, o, nt * 3);
    // flat normals are fine for the stress view: compute per-vertex from faces
    var nr = new Float32Array(nv * 3), P = function (i, d) { return pos[i * 3 + d]; };
    for (var t = 0; t < nt; t++) {
      var a = idx[t * 3], b = idx[t * 3 + 1], c = idx[t * 3 + 2];
      var ux = P(b, 0) - P(a, 0), uy = P(b, 1) - P(a, 1), uz = P(b, 2) - P(a, 2), vx = P(c, 0) - P(a, 0), vy = P(c, 1) - P(a, 1), vz = P(c, 2) - P(a, 2);
      var nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
      [a, b, c].forEach(function (i) { nr[i * 3] += nx; nr[i * 3 + 1] += ny; nr[i * 3 + 2] += nz; });
    }
    var n8 = new Int8Array(nv * 3);
    for (var i = 0; i < nv; i++) { var l = Math.hypot(nr[i * 3], nr[i * 3 + 1], nr[i * 3 + 2]) || 1; for (var d = 0; d < 3; d++) n8[i * 3 + d] = Math.round(127 * nr[i * 3 + d] / l); }
    var g = { nv: nv, nt: nt, big: true, partial: !!rec.partial };
    g.vb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.vb); gl.bufferData(gl.ARRAY_BUFFER, pos, gl.STATIC_DRAW);
    g.nb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.nb); gl.bufferData(gl.ARRAY_BUFFER, n8, gl.STATIC_DRAW);
    g.sb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.sb); gl.bufferData(gl.ARRAY_BUFFER, s8, gl.STATIC_DRAW);
    g.ib = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, g.ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, idx, gl.STATIC_DRAW);
    return g;
  }

  // ---------------- parts ----------------
  var parts = [], byId = {}, protos = {};
  var st = { mode: 'fold', seq: 0, steer: 0, lean: 0, col: 'material', hover: null, edges: true };
  var VS = {}, SEL = {}, HOV = null;                    // by part id: 'h' hidden, 'x' see-through (nothing: shown as usual); the selected parts; the parts under the pointer in the list
  function partColor(p) {
    if (st.col === 'source') return SRC[p.src][theme];
    if (st.col === 'stress') return theme === 'dark' ? [0.32, 0.33, 0.35] : [0.78, 0.79, 0.8];
    return p.color;
  }
  var DECK = { deck_r: 1, deck_f: 1, foam: 1, griptape: 1 };
  var KIT = 'mine', REAR = 'frame';                                  // the two switches: your parts or the public kit's; the rear plates with the frame or plain
  function offVariant(p) { return (p.kit && p.kit !== KIT) || (p.rear && p.rear !== REAR); }
  function hidden(p) { return VS[p.id] === 'h' || offVariant(p); }
  function isShell(p) { return VS[p.id] === 'x'; }
  function isDeck(p) { return !!(DECK[p.bom] || (p.proto && /fhcs_M5x20/.test(p.proto))); }
  function isBay(p) { return p.bom === 'bulkhead' || p.bom === 'bayfront' || p.bom === 'bellypan' || p.bom === 'beltguard'; }
  function isWire(p) { return p.bom === 'wiring'; }

  // ---------------- camera ----------------
  var cam = { yaw: 36 * D, pitch: 22 * D, dist: 2200, target: [450, 140, 0], fov: 32 * D }, VP = null, eyeV = [0, 0, 0];
  var LIGHT = [0.42, 0.85, 0.32];
  function persp(fovy, aspect, n, f) { var t = 1 / Math.tan(fovy / 2), m = new Float32Array(16); m[0] = t / aspect; m[5] = t; m[10] = (f + n) / (n - f); m[11] = -1; m[14] = 2 * f * n / (n - f); return m; }
  function sub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
  function cross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
  function nrm(a) { var l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; }
  function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  function lookAt(e, c, u) { var z = nrm(sub(e, c)), x = nrm(cross(u, z)), y = cross(z, x); return new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, e), -dot(y, e), -dot(z, e), 1]); }

  // ---------------- grid ----------------
  function gridBuf(step, skip) {
    var a = [], R = 1500;
    for (var x = -R; x <= R; x += step) { if (skip && x % skip === 0) continue; a.push(x + 450, 0, -R, x + 450, 0, R, -R + 450, 0, x, R + 450, 0, x); }
    var b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(a), gl.STATIC_DRAW); return { b: b, n: a.length / 3 };
  }
  var GRID_MINOR = gridBuf(50, 250), GRID_MAJOR = gridBuf(250, 0);

  // ---------------- pose ----------------
  var B = poses({}), cur = {};
  function state() {
    if (st.mode === 'ride') return { steer: st.steer, lean: st.lean };
    return seqState(st.seq);
  }
  function updatePose() {
    cur = state(); B = poses(cur);
    if (parts.length && (cur.fold || 0) > 0.01) {          // folding swings both halves about the grip: lift so the lowest point stays on the floor
      var lo = 1e9;
      parts.forEach(function (p) {
        if (p.small || p.bom === 'wiring') return;
        var M = partM(p), g = p.g;
        if (p.body === 'rwheel' || p.body === 'fwheel') { var cx = p.body === 'rwheel' ? 0 : K.W; lo = Math.min(lo, M[1] * cx + M[5] * K.Y0 + M[13] - K.Y0); return; }
        for (var i = 0; i < 8; i++) {
          var c = [(i & 1 ? g.hi : g.lo)[0], (i & 2 ? g.hi : g.lo)[1], (i & 4 ? g.hi : g.lo)[2]];
          lo = Math.min(lo, M[1] * c[0] + M[5] * c[1] + M[9] * c[2] + M[13]);
        }
      });
      if (lo < 0) { var T = trans(0, -lo, 0); for (var k in B) B[k] = mul(T, B[k]); }
    }
    hud(); dirty();
  }
  function partM(p) { return p.inst ? mul(B[p.body], p.inst) : B[p.body]; }

  // ---------------- frame ----------------
  var raf = 0;
  function dirty() { if (!raf) raf = requestAnimationFrame(frame); }
  function resize() { var dpr = Math.min(2, window.devicePixelRatio || 1), w = Math.max(1, Math.round(cv.clientWidth * dpr)), h = Math.max(1, Math.round(cv.clientHeight * dpr)); if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; } }
  function isHi(p) { return !!(SEL[p.id] || (HOV && HOV[p.id]) || (st.hover && p === st.hover)); }
  function frame() {
    raf = 0; resize();
    if (!parts.length) return;
    var pal = PAL[theme], cp = Math.cos(cam.pitch);
    var e = [cam.target[0] + cam.dist * cp * Math.cos(cam.yaw), cam.target[1] + cam.dist * Math.sin(cam.pitch), cam.target[2] + cam.dist * cp * Math.sin(cam.yaw)];
    eyeV = e;
    VP = mul(persp(cam.fov, cv.width / cv.height, Math.max(5, cam.dist / 80), cam.dist * 12), lookAt(e, cam.target, [0, 1, 0]));
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, cv.width, cv.height);
    gl.clearColor(pal.bg[0], pal.bg[1], pal.bg[2], 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.disable(gl.CULL_FACE);
    var U = PR.u; gl.useProgram(PR.p);
    gl.uniformMatrix4fv(U.uVP, false, VP); gl.uniform3fv(U.uEye, e); gl.uniform3fv(U.uL, LIGHT); gl.uniform1f(U.uQ, 1);
    gl.uniform3fv(U.uSky, pal.sky); gl.uniform3fv(U.uGround, pal.ground); gl.uniform3fv(U.uHiCol, pal.hi);
    gl.uniform4fv(U.uShadowCol, pal.shadow); gl.uniform1f(U.uShadow, 0); gl.uniform1f(U.uHi, 0); gl.uniform1f(U.uStress, 0);
    gl.disableVertexAttribArray(2); gl.vertexAttrib1f(2, 0);
    if (cam.pitch > 0.02) {
      gl.uniformMatrix4fv(U.uM, false, ident()); gl.uniform1f(U.uUnlit, 1); gl.uniform1f(U.uAlpha, 1); gl.disableVertexAttribArray(1); gl.vertexAttrib3f(1, 0, 1, 0);
      [[GRID_MINOR, pal.minor], [GRID_MAJOR, pal.major]].forEach(function (g) { gl.uniform3fv(U.uColor, g[1]); gl.bindBuffer(gl.ARRAY_BUFFER, g[0].b); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 12, 0); gl.drawArrays(gl.LINES, 0, g[0].n); });
      // soft planar shadow
      gl.uniform1f(U.uUnlit, 0); gl.uniform1f(U.uQ, QS);
      gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); gl.uniform1f(U.uShadow, 1);
      parts.forEach(function (p) { if (hidden(p) || isShell(p) || p.small) return; gl.uniformMatrix4fv(U.uM, false, partM(p)); drawTris(p.g); });
      gl.uniform1f(U.uShadow, 0); gl.depthMask(true); gl.disable(gl.BLEND);
    }
    gl.uniform1f(U.uQ, QS); gl.uniform1f(U.uUnlit, 0); gl.uniform1f(U.uAlpha, 1);
    gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1.0, 1.0);
    var opaque = parts.filter(function (p) { return !hidden(p) && !isShell(p); });
    opaque.forEach(function (p) {
      gl.uniformMatrix4fv(U.uM, false, partM(p));
      var sm = st.col === 'stress' && SMAP[p.id];
      if (sm && !sm.partial) { drawStress(sm); return; }
      gl.uniform3fv(U.uColor, partColor(p)); gl.uniform1f(U.uSpec, p.spec); gl.uniform1f(U.uHi, isHi(p) ? 1 : 0);
      drawTris(p.g);
      if (sm) { gl.disable(gl.POLYGON_OFFSET_FILL); drawStress(sm); gl.enable(gl.POLYGON_OFFSET_FILL); }   // map covers only the analysed piece: draw it over the grey part
    });
    gl.disable(gl.POLYGON_OFFSET_FILL);
    if (st.edges) {
      gl.uniform1f(U.uUnlit, 1); gl.uniform1f(U.uHi, 0); gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.uniform3fv(U.uColor, pal.edge); gl.uniform1f(U.uAlpha, pal.edgeA);
      opaque.forEach(function (p) { if (st.col === 'stress' && SMAP[p.id] && !SMAP[p.id].partial) return; if (!p.g.eb) return; gl.uniformMatrix4fv(U.uM, false, partM(p)); drawEdges(p.g); });
      gl.disable(gl.BLEND); gl.uniform1f(U.uUnlit, 0); gl.uniform1f(U.uAlpha, 1);
    }
    var tr = parts.filter(function (p) { return !hidden(p) && isShell(p); });
    if (tr.length) {
      gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false);
      tr.forEach(function (p) { gl.uniformMatrix4fv(U.uM, false, partM(p)); gl.uniform3fv(U.uColor, partColor(p)); gl.uniform1f(U.uAlpha, isHi(p) ? 0.45 : 0.22); gl.uniform1f(U.uSpec, 0.1); gl.uniform1f(U.uHi, isHi(p) ? 1 : 0); drawTris(p.g); });
      gl.uniform3fv(U.uColor, pal.edge); gl.uniform1f(U.uUnlit, 1); gl.uniform1f(U.uAlpha, 0.6);
      tr.forEach(function (p) { gl.uniformMatrix4fv(U.uM, false, partM(p)); drawEdges(p.g); });
      gl.uniform1f(U.uUnlit, 0); gl.depthMask(true); gl.disable(gl.BLEND); gl.uniform1f(U.uAlpha, 1);
    }
    if (pendingPick) { var pp = pendingPick; pendingPick = null; doPick(pp); }
    drawMeasure();
  }

  // ---------------- picking ----------------
  var pfb = null, ptex = null, prb = null, pw = 0, ph = 0, pendingPick = null;
  function ensurePick() {
    if (pfb && pw === cv.width && ph === cv.height) return;
    if (pfb) { gl.deleteFramebuffer(pfb); gl.deleteTexture(ptex); gl.deleteRenderbuffer(prb); }
    pw = cv.width; ph = cv.height;
    ptex = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, ptex); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, pw, ph, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    prb = gl.createRenderbuffer(); gl.bindRenderbuffer(gl.RENDERBUFFER, prb); gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT16, pw, ph);
    pfb = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, pfb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, ptex, 0); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, prb);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }
  function doPick(q) {
    ensurePick();
    gl.bindFramebuffer(gl.FRAMEBUFFER, pfb); gl.viewport(0, 0, pw, ph); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.disable(gl.BLEND); gl.enable(gl.DEPTH_TEST); gl.useProgram(PK.p); gl.uniformMatrix4fv(PK.u.uVP, false, VP); gl.uniform1f(PK.u.uShadow, 0); gl.uniform1f(PK.u.uQ, QS);
    [true, false].forEach(function (shells) { if (!shells) gl.clear(gl.DEPTH_BUFFER_BIT); parts.forEach(function (p, k) {          // see-through parts first: any solid part is drawn over them
      if (hidden(p) || isShell(p) !== shells) return;
      var id = k + 1; gl.uniformMatrix4fv(PK.u.uM, false, partM(p)); gl.uniform3fv(PK.u.uPick, [(id & 255) / 255, ((id >> 8) & 255) / 255, ((id >> 16) & 255) / 255]); drawTris(p.g);
    }); });
    var dpr = cv.width / cv.clientWidth, px = new Uint8Array(4);
    gl.readPixels(Math.floor(q.x * dpr), Math.floor(ph - q.y * dpr - 1), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    var id = px[0] + (px[1] << 8) + (px[2] << 16); q.cb(id ? parts[id - 1] : null);
  }
  function requestPick(x, y, cb) { pendingPick = { x: x, y: y, cb: cb }; dirty(); }

  // ---------------- measure: two points on the model, distance in mm ----------------
  // The GPU pick finds the part under the cursor; an exact ray-triangle test on that part's own mesh gives the point.
  // Points are kept in the part's local frame, so a measurement follows the model while it folds or steers.
  var MS = { on: false, a: null, b: null, h: null };
  var mEl = { h: $('mh'), l: $('ml'), a: $('ma'), b: $('mb'), lab: $('mlabel'), hud: $('mhud'), txt: $('mtxt'), btn: $('measure'), hint: $('hint') };
  var HINT0 = mEl.hint ? mEl.hint.textContent : '';
  function inv4(m) {
    var a00 = m[0], a01 = m[1], a02 = m[2], a03 = m[3], a10 = m[4], a11 = m[5], a12 = m[6], a13 = m[7], a20 = m[8], a21 = m[9], a22 = m[10], a23 = m[11], a30 = m[12], a31 = m[13], a32 = m[14], a33 = m[15];
    var b00 = a00 * a11 - a01 * a10, b01 = a00 * a12 - a02 * a10, b02 = a00 * a13 - a03 * a10, b03 = a01 * a12 - a02 * a11, b04 = a01 * a13 - a03 * a11, b05 = a02 * a13 - a03 * a12;
    var b06 = a20 * a31 - a21 * a30, b07 = a20 * a32 - a22 * a30, b08 = a20 * a33 - a23 * a30, b09 = a21 * a32 - a22 * a31, b10 = a21 * a33 - a23 * a31, b11 = a22 * a33 - a23 * a32;
    var det = b00 * b11 - b01 * b10 + b02 * b09 + b03 * b08 - b04 * b07 + b05 * b06; if (!det) return null; det = 1 / det;
    return [(a11 * b11 - a12 * b10 + a13 * b09) * det, (a02 * b10 - a01 * b11 - a03 * b09) * det, (a31 * b05 - a32 * b04 + a33 * b03) * det, (a22 * b04 - a21 * b05 - a23 * b03) * det,
            (a12 * b08 - a10 * b11 - a13 * b07) * det, (a00 * b11 - a02 * b08 + a03 * b07) * det, (a32 * b02 - a30 * b05 - a33 * b01) * det, (a20 * b05 - a22 * b02 + a23 * b01) * det,
            (a10 * b10 - a11 * b08 + a13 * b06) * det, (a01 * b08 - a00 * b10 - a03 * b06) * det, (a30 * b04 - a31 * b02 + a33 * b00) * det, (a21 * b02 - a20 * b04 - a23 * b00) * det,
            (a11 * b07 - a10 * b09 - a12 * b06) * det, (a00 * b09 - a01 * b07 + a02 * b06) * det, (a31 * b01 - a30 * b03 - a32 * b00) * det, (a20 * b03 - a21 * b01 + a22 * b00) * det];
  }
  function xfP(M, p) { return [M[0] * p[0] + M[4] * p[1] + M[8] * p[2] + M[12], M[1] * p[0] + M[5] * p[1] + M[9] * p[2] + M[13], M[2] * p[0] + M[6] * p[1] + M[10] * p[2] + M[14]]; }
  function xfV(M, v) { return [M[0] * v[0] + M[4] * v[1] + M[8] * v[2], M[1] * v[0] + M[5] * v[1] + M[9] * v[2], M[2] * v[0] + M[6] * v[1] + M[10] * v[2]]; }
  function screenRay(x, y) {
    var IV = inv4(VP), nx = 2 * x / cv.clientWidth - 1, ny = 1 - 2 * y / cv.clientHeight;
    function un(z) { var w = IV[3] * nx + IV[7] * ny + IV[11] * z + IV[15]; return [(IV[0] * nx + IV[4] * ny + IV[8] * z + IV[12]) / w, (IV[1] * nx + IV[5] * ny + IV[9] * z + IV[13]) / w, (IV[2] * nx + IV[6] * ny + IV[10] * z + IV[14]) / w]; }
    var a = un(-1), b = un(1); return { o: a, d: nrm(sub(b, a)) };
  }
  function hitPart(p, ray) {                     // first point where the ray meets this part's triangles, in the part's own frame (mm)
    var g = p.g; if (!g || !g.pos) return null;
    var Mi = inv4(partM(p)); if (!Mi) return null;
    var o = xfP(Mi, ray.o), d = xfV(Mi, ray.d), P = g.pos, I = g.idx, q = QS, best = Infinity, E = 1e-5;
    var ox = o[0], oy = o[1], oz = o[2], dx = d[0], dy = d[1], dz = d[2];
    for (var k = 0, n = g.nt * 3; k < n; k += 3) {
      var i0 = I[k] * 3, i1 = I[k + 1] * 3, i2 = I[k + 2] * 3;
      var ax = P[i0] * q, ay = P[i0 + 1] * q, az = P[i0 + 2] * q;
      var e1x = P[i1] * q - ax, e1y = P[i1 + 1] * q - ay, e1z = P[i1 + 2] * q - az, e2x = P[i2] * q - ax, e2y = P[i2 + 1] * q - ay, e2z = P[i2 + 2] * q - az;
      var px = dy * e2z - dz * e2y, py = dz * e2x - dx * e2z, pz = dx * e2y - dy * e2x, det = e1x * px + e1y * py + e1z * pz;
      if (det > -1e-12 && det < 1e-12) continue;
      var inv = 1 / det, tx = ox - ax, ty = oy - ay, tz = oz - az, u = (tx * px + ty * py + tz * pz) * inv;
      if (u < -E || u > 1 + E) continue;
      var qx = ty * e1z - tz * e1y, qy = tz * e1x - tx * e1z, qz = tx * e1y - ty * e1x, v = (dx * qx + dy * qy + dz * qz) * inv;
      if (v < -E || u + v > 1 + E) continue;
      var t = (e2x * qx + e2y * qy + e2z * qz) * inv;
      if (t > 0 && t < best) best = t;
    }
    return best < Infinity ? [ox + dx * best, oy + dy * best, oz + dz * best] : null;
  }
  function wpt(m) { return xfP(partM(m.p), m.l); }
  function proj(w) {
    var cx = VP[0] * w[0] + VP[4] * w[1] + VP[8] * w[2] + VP[12], cy = VP[1] * w[0] + VP[5] * w[1] + VP[9] * w[2] + VP[13], cw = VP[3] * w[0] + VP[7] * w[1] + VP[11] * w[2] + VP[15];
    return cw > 1e-6 ? [(cx / cw + 1) / 2 * cv.clientWidth, (1 - cy / cw) / 2 * cv.clientHeight] : null;
  }
  function fmtL(L) { return L.toFixed(1) + ' mm'; }
  function vis(el, on) { el.style.display = on ? '' : 'none'; }
  function dot2(el, s) { vis(el, !!s); if (s) { el.setAttribute('cx', s[0].toFixed(1)); el.setAttribute('cy', s[1].toFixed(1)); } }
  function drawMeasure() {
    if (!mEl.txt || !VP) return;
    var A = MS.a && wpt(MS.a), Bm = MS.b || MS.h, Bw = Bm && wpt(Bm), sa = A && proj(A), sb = Bw && proj(Bw), both = !!(sa && sb);
    dot2(mEl.a, sa); dot2(mEl.b, sb);
    [mEl.h, mEl.l].forEach(function (el) { vis(el, both); if (both) { el.setAttribute('x1', sa[0].toFixed(1)); el.setAttribute('y1', sa[1].toFixed(1)); el.setAttribute('x2', sb[0].toFixed(1)); el.setAttribute('y2', sb[1].toFixed(1)); } });
    mEl.l.classList.toggle('live', !MS.b);
    var L = A && Bw ? Math.hypot(Bw[0] - A[0], Bw[1] - A[1], Bw[2] - A[2]) : 0;
    mEl.lab.hidden = !both;
    if (both) { mEl.lab.style.left = ((sa[0] + sb[0]) / 2).toFixed(1) + 'px'; mEl.lab.style.top = ((sa[1] + sb[1]) / 2).toFixed(1) + 'px'; mEl.lab.textContent = fmtL(L); }
    if (!MS.on) return;
    var m = '<span class="muted">', h;
    if (!MS.a) h = 'Click a point on the model.';
    else if (!MS.b) h = m + 'from</span> ' + esc(MS.a.p.name) + '<br>' + (MS.h ? '<b>' + fmtL(L) + '</b> to the cursor · ' : '') + m + 'click a second point</span>';
    else h = '<b>' + fmtL(L) + '</b> ' + m + '(' + (L / 10).toFixed(1) + ' cm)</span><br>' + m + 'along</span> ' + Math.abs(Bw[0] - A[0]).toFixed(1) + ' · ' + m + 'up</span> ' + Math.abs(Bw[1] - A[1]).toFixed(1) +
      ' · ' + m + 'across</span> ' + Math.abs(Bw[2] - A[2]).toFixed(1) + ' mm<br>' + m + 'from</span> ' + esc(MS.a.p.name) + '<br>' + m + 'to</span> ' + esc(MS.b.p.name) + '<br>' + m + 'a new click starts again · Esc clears</span>';
    if (mEl.txt._h !== h) { mEl.txt.innerHTML = h; mEl.txt._h = h; }
  }
  function measureClick(x, y) {
    requestPick(x, y, function (hit) {
      var pt = hit ? hitPart(hit, screenRay(x, y)) : null; if (!pt) return;
      var m = { p: hit, l: pt };
      if (!MS.a || MS.b) { MS.a = m; MS.b = null; } else MS.b = m;
      MS.h = null; drawMeasure();
    });
  }
  function setMeasure(on) {
    MS.on = !!on; MS.a = MS.b = MS.h = null;
    if (mEl.btn) mEl.btn.setAttribute('aria-pressed', MS.on ? 'true' : 'false');
    cv.parentNode.classList.toggle('measuring', MS.on);
    if (mEl.hud) mEl.hud.hidden = !MS.on;
    if (mEl.hint) mEl.hint.textContent = MS.on ? 'click two points to measure · a new click starts again · Esc clears · M to stop' : HINT0;
    st.hover = null; hideTip(); drawMeasure(); dirty();
  }
  if (mEl.btn) mEl.btn.addEventListener('click', function () { setMeasure(!MS.on); });
  document.addEventListener('keydown', function (e) {
    var t = e.target && e.target.tagName;
    if (t === 'INPUT' || t === 'TEXTAREA' || t === 'SELECT' || e.metaKey || e.ctrlKey || e.altKey || !parts.length) return;
    if (e.key === 'm' || e.key === 'M') { setMeasure(!MS.on); e.preventDefault(); }
    else if (e.key === 'Escape' && MS.on) { if (MS.a) { MS.a = MS.b = MS.h = null; drawMeasure(); } else setMeasure(false); }
  });

  // ---------------- interaction ----------------
  var ptrs = {}, drag = null, pinch = null;
  function rel(e) { var r = cv.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; }
  cv.addEventListener('contextmenu', function (e) { e.preventDefault(); });
  cv.addEventListener('pointerdown', function (e) {
    cv.setPointerCapture(e.pointerId); ptrs[e.pointerId] = rel(e);
    var ids = Object.keys(ptrs);
    if (ids.length === 2) { var a = ptrs[ids[0]], b = ptrs[ids[1]]; pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), m: { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 } }; drag = null; }
    else drag = { p: rel(e), moved: 0, pan: e.button === 2 || e.button === 1 || e.shiftKey };
    hideTip();
  });
  cv.addEventListener('pointermove', function (e) {
    var p = rel(e); if (ptrs[e.pointerId]) ptrs[e.pointerId] = p;
    var ids = Object.keys(ptrs);
    if (pinch && ids.length === 2) {
      var a = ptrs[ids[0]], b = ptrs[ids[1]], d = Math.hypot(a.x - b.x, a.y - b.y), m = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
      if (d > 0 && pinch.d > 0) cam.dist = clampDist(cam.dist * pinch.d / d);
      pan(m.x - pinch.m.x, m.y - pinch.m.y); pinch = { d: d, m: m }; dirty(); return;
    }
    if (drag) {
      var dx = p.x - drag.p.x, dy = p.y - drag.p.y; drag.p = p; drag.moved += Math.abs(dx) + Math.abs(dy);
      if (drag.pan) pan(dx, dy); else { cam.yaw += dx * 0.008; cam.pitch = Math.max(-1.2, Math.min(1.553, cam.pitch + dy * 0.008)); }
      dirty(); return;
    }
    if (e.pointerType === 'mouse') requestPick(p.x, p.y, function (hit) {
      if (MS.on) { if (MS.a && !MS.b) { var pt = hit ? hitPart(hit, screenRay(p.x, p.y)) : null; MS.h = pt ? { p: hit, l: pt } : null; drawMeasure(); } return; }
      var prev = st.hover; st.hover = hit; if (hit) showTip(hit, p); else hideTip(); if (prev !== hit) dirty(); });
  });
  function endPtr(e) {
    var click = drag && drag.moved < 5 && Object.keys(ptrs).length === 1, p = rel(e);
    delete ptrs[e.pointerId]; if (Object.keys(ptrs).length < 2) pinch = null;
    if (click && MS.on) measureClick(p.x, p.y);
    else if (click) requestPick(p.x, p.y, function (hit) { pickParts(hit ? [hit] : [], e.shiftKey || e.metaKey, true); if (hit && e.pointerType !== 'mouse') showTip(hit, p); });
    drag = null;
  }
  cv.addEventListener('pointerup', endPtr); cv.addEventListener('pointercancel', endPtr);
  cv.addEventListener('pointerleave', function () { if (!drag) { st.hover = null; hideTip(); dirty(); } });
  cv.addEventListener('wheel', function (e) { e.preventDefault(); cam.dist = clampDist(cam.dist * Math.exp(e.deltaY * 0.0011)); dirty(); }, { passive: false });
  cv.addEventListener('dblclick', function () { if (!MS.on) fitView(); });
  function clampDist(d) { return Math.max(60, Math.min(9000, d)); }
  function pan(dx, dy) {
    var cp = Math.cos(cam.pitch), fwd = nrm([-cp * Math.cos(cam.yaw), -Math.sin(cam.pitch), -cp * Math.sin(cam.yaw)]);
    var right = nrm(cross(fwd, [0, 1, 0])), up = cross(right, fwd), wpp = 2 * cam.dist * Math.tan(cam.fov / 2) / Math.max(1, cv.clientHeight);
    for (var d = 0; d < 3; d++) cam.target[d] += (-dx * right[d] + dy * up[d]) * wpp;
  }
  var tip = $('tip');
  function showTip(p, at) {
    tip.innerHTML = '<b>' + esc(p.name) + '</b> <span class="chip s-' + p.src + '">' + p.src + '</span>' + (p.make ? '<br><span class="muted">' + esc(p.make) + '</span>' : '');
    tip.hidden = false;
    var W = cv.clientWidth, tw = tip.offsetWidth, x = Math.min(at.x + 14, W - tw - 8);
    tip.style.left = Math.max(8, x) + 'px'; tip.style.top = Math.min(at.y + 16, cv.clientHeight - tip.offsetHeight - 8) + 'px';
  }
  function hideTip() { tip.hidden = true; }

  // ---------------- selection / inspector ----------------
  function fmtMass(g) { return g >= 1000 ? (g / 1000).toFixed(2) + ' kg' : g >= 10 ? g.toFixed(0) + ' g' : g.toFixed(1) + ' g'; }
  var FAST = /^(shcs|fhcs|bhcsf|bhcs|washerL|washer|nyloc|fnut|hnut|hbolt|tnut|pem)/;
  var NICE = { shcs: 'Cap screw', fhcs: 'Countersunk screw', bhcs: 'Button head screw', bhcsf: 'Flanged button head screw', washer: 'Washer', washerL: 'Large washer', nyloc: 'Lock nut', fnut: 'Flange nut', hnut: 'Hex nut', hbolt: 'Hex bolt', tnut: 'Thin nut' };
  function labelOf(p) {
    var m = FAST.exec(p.id);
    if (m && NICE[m[1]]) return NICE[m[1]] + ' ' + p.name.replace(/^\S+\s*/, '').replace('x', ' × ');
    if (m) return 'Pressed-in nut ' + ((/PEM (\S+)/.exec(p.name) || [0, ''])[1]);
    return p.name.split(/[(:]/)[0].trim();
  }
  function placeOf(p) {
    var c = p.inst ? [p.inst[12], p.inst[13], p.inst[14]] : p.cg; if (!c) return p.id;
    return (c[2] > 4 ? 'right' : c[2] < -4 ? 'left' : 'middle') + ' · x ' + Math.round(c[0]) + ' · height ' + Math.round(c[1]);
  }
  function selected() { return parts.filter(function (p) { return SEL[p.id]; }); }
  function alike(p) { var l = labelOf(p); return parts.filter(function (q) { return q.bom === p.bom && labelOf(q) === l; }); }
  function setVS(list, v) {                                          // v: 'h', 'x' or '' (shown)
    if (!list.length) return;
    UNDO.push(JSON.stringify(VS)); if (UNDO.length > 60) UNDO.shift();
    list.forEach(function (p) { if (v) VS[p.id] = v; else delete VS[p.id]; });
    if (st.hover && hidden(st.hover)) { st.hover = null; hideTip(); }
    shown();
  }
  function shown() { paintTree(); card(); syncChecks(); dirty(); }
  function every(f, v) { var q = parts.filter(f); return q.length > 0 && q.every(function (p) { return VS[p.id] === v; }); }
  function syncChecks() { $('hidedeck').checked = every(isDeck, 'h'); $('xray').checked = every(isBay, 'x'); $('wires').checked = !every(isWire, 'h'); }
  function isolate(list) { if (!list.length) return; var keep = {}; list.forEach(function (p) { keep[p.id] = 1; }); UNDO.push(JSON.stringify(VS)); parts.forEach(function (p) { if (keep[p.id]) delete VS[p.id]; else VS[p.id] = 'h'; }); shown(); fitView(); }
  function toggle(list, v) { if (list.length) setVS(list, list.every(function (p) { return VS[p.id] === v; }) ? '' : v); }
  function showAll() { setVS(parts, ''); }
  function undo() { if (UNDO.length) { VS = JSON.parse(UNDO.pop()); shown(); } }
  function pickParts(list, add, fromModel) {
    if (!add) SEL = {};
    var all = add && list.length && list.every(function (p) { return SEL[p.id]; });
    list.forEach(function (p) { if (all) delete SEL[p.id]; else SEL[p.id] = 1; });
    card(); if (fromModel && list.length === 1 && SEL[list[0].id]) reveal(list[0]); paintTree(); dirty();
  }
  function card() {
    var el = $('selcard'), ps = selected();
    if (!ps.length) { el.innerHTML = '<span class="muted">Click a part in the model or in the list on the left. Shift-click adds more parts.</span>'; return; }
    var p0 = ps[0], same = alike(p0), one = ps.length === 1, h, g = ps.reduce(function (t, p) { return t + (p.mass_g || 0); }, 0);
    if (one) h = '<div><b>' + esc(p0.name) + '</b> <span class="chip s-' + p0.src + '">' + p0.src + '</span></div><span class="muted">' + esc(placeOf(p0)) + ' mm</span>';
    else { var nm = {}; ps.forEach(function (p) { var l = labelOf(p); nm[l] = (nm[l] || 0) + 1; }); var ks = Object.keys(nm);
      h = '<div><b>' + ps.length + ' parts selected</b></div><span class="muted">' + esc(ks.slice(0, 6).map(function (k) { return nm[k] > 1 ? nm[k] + ' × ' + k : k; }).join(' · ')) + (ks.length > 6 ? ' …' : '') + '</span>'; }
    if (one && p0.make) h += '<div>' + esc(p0.make) + '</div>';
    if (one && p0.mat) h += '<div><span class="muted">material</span> ' + esc(p0.mat) + '</div>';
    if (g) h += '<div><span class="muted">mass</span> ' + fmtMass(g) + '</div>';
    if (one && p0.file) h += '<div><span class="muted">file</span> ' + esc(p0.file) + '</div>';
    if (one && p0.note) h += '<div class="muted">' + esc(p0.note) + '</div>';
    if (one && p0.ports && p0.ports.length) h += '<div class="ports">' + p0.ports.map(function (q) { return '<div><b>' + esc(q.name) + '</b> <span class="muted">' + esc(q.cable || '') + '</span></div>'; }).join('') + '</div>';
    var H = ps.every(hidden), X = ps.every(isShell), B2 = function (act, text, key, on) { return '<button class="btn" type="button" data-act="' + act + '"' + (on === undefined ? '' : ' aria-pressed="' + on + '"') + '>' + text + (key ? ' <small>' + key + '</small>' : '') + '</button>'; };
    h += '<div class="acts">' + B2('h', H ? 'SHOW' : 'HIDE', 'H', H) + B2('x', 'SEE-THROUGH', 'X', X) + B2('i', 'ONLY THIS', 'I') + B2('f', 'ZOOM TO IT', 'F') + (one && same.length > 1 ? B2('s', 'ALL ' + same.length + ' ALIKE', 'S') : '') + '</div>';
    el.innerHTML = h;
  }
  function act(k) {
    var ps = selected();
    if (k === 'a') showAll(); else if (k === 'u') undo();
    else if (!ps.length) return;
    else if (k === 'h') toggle(ps, 'h'); else if (k === 'x') toggle(ps, 'x'); else if (k === 'i') isolate(ps); else if (k === 'f') fitView(ps);
    else if (k === 's') { var q = {}; ps.forEach(function (p) { alike(p).forEach(function (r) { q[r.id] = r; }); }); pickParts(Object.keys(q).map(function (i) { return q[i]; }), false); }
  }
  $('selcard').addEventListener('click', function (e) { var b = e.target.closest('[data-act]'); if (b) act(b.getAttribute('data-act')); });
  document.addEventListener('keydown', function (e) {
    var t = e.target && e.target.tagName;
    if (e.key === 'Escape') { if (MS.on) return; if (t === 'INPUT') { e.target.blur(); return; } if ($('stage').classList.contains('full')) full(false); else if (selected().length) pickParts([], false); return; }
    if (t === 'INPUT' && e.target.type !== 'checkbox' && e.target.type !== 'range' || t === 'TEXTAREA' || t === 'SELECT' || e.metaKey || e.ctrlKey || e.altKey || !parts.length) return;
    var k = e.key.toLowerCase(); if ('hxifsau'.indexOf(k) >= 0 && k.length === 1) { act(k); e.preventDefault(); }
  });

  // ---------------- parts list (left) ----------------
  var UNDO = [], OPEN = {}, TREE = [], ROWS = [], query = '';
  var EYE = UIKit.icon('eye-cut'), GHOST = UIKit.icon('transparent');          // (15 Dec: the kit's icons, ui-kit.js, inlined before this file)
  var GROUPS = [
    ['Public kit: packs, controller, switch and their wires', function (p) { return p.kit === 'public'; }],
    ['Screws, nuts and washers', function (p) { return FAST.test(p.id); }], ['Wiring', isWire],
    ['Decks, brackets and grip tape', function (p) { return /^(deck_|grip_|clip_|clipr_)/.test(p.id); }],
    ['Latch: how the wheel moves aside', function (p) { return /^(cbar|latch|lt_|cfs_|cup$)/.test(p.id); }],
    ['Hinge, grip and lock', function (p) { return /^(pin$|piv_|det|leaf|lshim|grip$|endp|strut)/.test(p.id); }],
    ['Steering head (slides sideways)', function (p) { return /^(bar_|bsh_|bush_)/.test(p.id) || /^(car|yoke|espr)/.test(p.body); }],
    ['Fork and front wheel', function (p) { return p.body === 'steer' || p.body === 'fwheel'; }],
    ['Front rails', function (p) { return /^rail_f/.test(p.id); }],
    ['Rear frame', function (p) { return /^(rail_r|drv|dsp_|rplt|xa_|xb_)/.test(p.id); }],
    ['Motor, belt and rear wheel', function (p) { return p.body === 'rwheel' || /^(axr|motor|mpulley|belt|mpost|mplate|bguard|foam_m)/.test(p.id); }],
    ['Battery box and electronics', function () { return true; }]];
  var ORDER = [0, 3, 4, 6, 7, 8, 9, 10, 11, 5, 2, 1];             // every group's place in GROUPS, in the order they are listed
  function makeTree() {
    var by = GROUPS.map(function () { return []; });
    parts.forEach(function (p) { if (offVariant(p)) return; for (var i = 0; i < GROUPS.length; i++) if (GROUPS[i][1](p)) { by[i].push(p); return; } });
    TREE = ORDER.filter(function (i) { return by[i].length; }).map(function (i) {
      var kinds = {}, seq = [];
      by[i].forEach(function (p) { var k = labelOf(p) + '|' + p.bom; if (!kinds[k]) { kinds[k] = { key: i + '|' + k, label: labelOf(p), parts: [] }; seq.push(kinds[k]); } kinds[k].parts.push(p); });
      if (i === 0) seq.sort(function (a, b) { return a.label.localeCompare(b.label, 'en', { numeric: true }); });
      return { key: 'g' + i, label: GROUPS[i][0], parts: by[i], kinds: seq };
    });
  }
  function buildTree() {
    var q = query.trim().toLowerCase(), h = []; ROWS = [];
    function row(cls, n, kids, open) {
      ROWS.push(n); var c = n.parts.length, name = esc(n.label);
      h.push('<div class="pt-r ' + cls + '" data-r="' + (ROWS.length - 1) + '">' + (kids ? '<button type="button" class="pt-t" data-do="open" aria-expanded="' + open + '" aria-label="Open or close ' + name + '">' + (open ? '▾' : '▸') + '</button>' : '<span class="pt-t"></span>') +
        '<button type="button" class="pt-n" data-do="sel" title="' + name + '">' + name + (c > 1 ? ' <small>' + c + '</small>' : '') + '</button>' +
        '<button type="button" class="pt-i pt-x" data-do="x" title="See-through" aria-label="See-through: ' + name + '">' + GHOST + '</button>' +
        '<button type="button" class="pt-i pt-e" data-do="h" title="Hide or show" aria-label="Hide or show: ' + name + '">' + EYE + '</button></div>');
    }
    TREE.forEach(function (g) {
      var ks = q ? g.kinds.filter(function (k) { return k.label.toLowerCase().indexOf(q) >= 0 || k.parts.some(function (p) { return (p.id + ' ' + p.name).toLowerCase().indexOf(q) >= 0; }); }) : g.kinds;
      if (!ks.length) return;
      var open = !!q || !!OPEN[g.key];
      row('pt-g', q ? { key: g.key, label: g.label, parts: ks.reduce(function (t, k) { return t.concat(k.parts); }, []) } : g, true, open);
      if (open) ks.forEach(function (k) {
        var many = k.parts.length > 1, o2 = many && !!OPEN[k.key]; row('pt-k', k, many, o2);
        if (o2) k.parts.forEach(function (p) { row('pt-p', { key: 'p|' + p.id, label: placeOf(p), parts: [p] }, false, false); });
      });
    });
    $('ptl').innerHTML = h.join('') || '<p class="muted pt-none">No part has that name.</p>'; paintTree();
  }
  function paintTree() {
    document.querySelectorAll('#ptl .pt-r').forEach(function (el) {
      var ps = ROWS[+el.getAttribute('data-r')].parts, nh = 0, nx = 0, ns = 0, n = ps.length;
      ps.forEach(function (p) { if (VS[p.id] === 'h') nh++; else if (VS[p.id] === 'x') nx++; if (SEL[p.id]) ns++; });
      el.classList.toggle('off', nh === n); el.classList.toggle('some', nh > 0 && nh < n); el.classList.toggle('on', ns === n || (ns > 0 && !el.classList.contains('pt-g')));
      el.querySelector('.pt-e').setAttribute('aria-pressed', nh === n ? 'true' : 'false');
      var x = el.querySelector('.pt-x'); x.setAttribute('aria-pressed', nx === n ? 'true' : 'false'); x.classList.toggle('some', nx > 0 && nx < n);
    });
    var H = 0, X = 0; parts.forEach(function (p) { if (VS[p.id] === 'h') H++; else if (VS[p.id] === 'x') X++; });
    $('ptcount').textContent = H || X ? (H ? H + ' hidden' : '') + (H && X ? ' · ' : '') + (X ? X + ' see-through' : '') : parts.length + ' parts';
    $('ptundo').disabled = !UNDO.length; $('ptall').disabled = !(H || X);
    var f = parts.filter(function (p) { return FAST.test(p.id); }), off = f.length && f.every(hidden); $('ptfast').textContent = off ? 'SHOW SCREWS' : 'HIDE SCREWS'; $('ptfast').setAttribute('aria-pressed', off ? 'true' : 'false');
  }
  function reveal(p) {                                                // open the list at this part
    if (query) { query = ''; $('ptq').value = ''; }
    TREE.forEach(function (g) { g.kinds.forEach(function (k) { if (k.parts.indexOf(p) >= 0) { OPEN[g.key] = true; if (k.parts.length > 1) OPEN[k.key] = true; } }); });
    buildTree();
    var el = [].slice.call(document.querySelectorAll('#ptl .pt-r')).reverse().filter(function (r) { var q = ROWS[+r.getAttribute('data-r')].parts; return q.length === 1 && q[0] === p; })[0], box = $('ptl');
    if (el) box.scrollTop = Math.max(0, el.offsetTop - box.offsetTop - box.clientHeight / 2 + 14);
  }
  function bindTree() {
    makeTree(); OPEN.g4 = true; buildTree();
    var box = $('ptl');
    box.addEventListener('click', function (e) {
      var r = e.target.closest('.pt-r'), b = e.target.closest('[data-do]'); if (!r || !b) return;
      var n = ROWS[+r.getAttribute('data-r')], d = b.getAttribute('data-do');
      if (d === 'open') { OPEN[n.key] = !OPEN[n.key]; var top = box.scrollTop; buildTree(); box.scrollTop = top; var again = box.querySelectorAll('.pt-r')[+r.getAttribute('data-r')]; if (again) again.querySelector('[data-do="open"]').focus({ preventScroll: true }); }
      else if (d === 'sel') pickParts(n.parts, e.shiftKey || e.metaKey, false);
      else toggle(n.parts, d);
    });
    box.addEventListener('dblclick', function (e) { var r = e.target.closest('.pt-r'); if (r && e.target.closest('.pt-n')) fitView(ROWS[+r.getAttribute('data-r')].parts); });
    box.addEventListener('mouseover', function (e) { var r = e.target.closest('.pt-r'), h = null; if (r) { h = {}; ROWS[+r.getAttribute('data-r')].parts.forEach(function (p) { h[p.id] = 1; }); } HOV = h; dirty(); });
    box.addEventListener('mouseleave', function () { HOV = null; dirty(); });
    $('ptq').addEventListener('input', function () { query = this.value; buildTree(); });
    $('ptall').addEventListener('click', showAll); $('ptundo').addEventListener('click', undo);
    $('ptfast').addEventListener('click', function () { toggle(parts.filter(function (p) { return FAST.test(p.id); }), 'h'); });
  }
  function full(on) { $('stage').classList.toggle('full', on); document.body.style.overflow = on ? 'hidden' : ''; $('full').setAttribute('aria-pressed', on ? 'true' : 'false'); $('full').textContent = on ? 'EXIT FULL SCREEN' : 'FULL SCREEN'; dirty(); }
  $('full').addEventListener('click', function () { full(!$('stage').classList.contains('full')); });

  // ---------------- camera fit / views ----------------
  function bounds(list) {
    var use = (list || parts).filter(function (p) { return (list || !hidden(p)) && !p.small; }); if (!use.length) use = (list || parts).filter(function (p) { return list || !hidden(p); });
    var lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
    use.forEach(function (p) {
      var M = partM(p), g = p.g;
      for (var i = 0; i < 8; i++) {
        var c = [(i & 1 ? g.hi : g.lo)[0], (i & 2 ? g.hi : g.lo)[1], (i & 4 ? g.hi : g.lo)[2]];
        var q = [M[0] * c[0] + M[4] * c[1] + M[8] * c[2] + M[12], M[1] * c[0] + M[5] * c[1] + M[9] * c[2] + M[13], M[2] * c[0] + M[6] * c[1] + M[10] * c[2] + M[14]];
        for (var d = 0; d < 3; d++) { lo[d] = Math.min(lo[d], q[d]); hi[d] = Math.max(hi[d], q[d]); }
      }
    });
    return use.length ? { lo: lo, hi: hi } : null;
  }
  function fitView(list) {
    var b = bounds(Array.isArray(list) ? list : null); if (!b) return; cam.target = [(b.lo[0] + b.hi[0]) / 2, (b.lo[1] + b.hi[1]) / 2, (b.lo[2] + b.hi[2]) / 2];
    var r = 0.5 * Math.hypot(b.hi[0] - b.lo[0], b.hi[1] - b.lo[1], b.hi[2] - b.lo[2]), aspect = Math.max(0.5, cv.clientWidth / Math.max(1, cv.clientHeight));
    var ex = [b.hi[0] - b.lo[0], b.hi[1] - b.lo[1], b.hi[2] - b.lo[2]], k = ex[1] > 0.6 * Math.max(ex[0], ex[2]) ? 1.05 : 0.8;   // tall (folded): fit the whole sphere
    var fit = Math.min(cam.fov, 2 * Math.atan(Math.tan(cam.fov / 2) * aspect)); cam.dist = clampDist(r / Math.sin(fit / 2) * k * (Array.isArray(list) ? 1.6 : 1)); dirty();
  }
  var VIEWS = { iso: [36, 22], side: [90, 3], top: [90, 89], front: [0, 6], rear: [180, 8], under: [30, -40], bay: [64, 58], nose: [-24, 12] };
  function setView(v) {
    var p = VIEWS[v]; cam.yaw = p[0] * D; cam.pitch = p[1] * D;
    if (v === 'bay') { setVS(parts.filter(isDeck), 'h'); cam.target = [325, 105, 0]; cam.dist = 760; dirty(); return; }
    if (v === 'nose') { cam.target = [800, 115, 20]; cam.dist = 620; dirty(); return; }
    fitView();
  }
  document.querySelectorAll('#views button[data-v]').forEach(function (b) { b.addEventListener('click', function () { setView(b.getAttribute('data-v')); }); });

  // ---------------- controls ----------------
  function seg(id, val, set) {
    document.querySelectorAll('#' + id + ' button').forEach(function (b) {
      b.setAttribute('aria-pressed', b.getAttribute('data-v') === val ? 'true' : 'false');
      if (!b._bound) { b._bound = true; b.addEventListener('click', function () { set(b.getAttribute('data-v')); }); }
    });
  }
  function setMode(v) { st.mode = v; seg('modes', v, setMode); $('pride').hidden = v !== 'ride'; $('pfold').hidden = v !== 'fold'; stop(); updatePose(); }
  function setCol(v) { st.col = v; seg('cols', v, setCol); $('legend').hidden = v !== 'source'; $('slegend').hidden = v !== 'stress'; dirty(); }
  $('hidedeck').addEventListener('change', function () { setVS(parts.filter(isDeck), this.checked ? 'h' : ''); });
  $('xray').addEventListener('change', function () { setVS(parts.filter(isBay), this.checked ? 'x' : ''); });
  $('wires').addEventListener('change', function () { setVS(parts.filter(isWire), this.checked ? '' : 'h'); });
  function segVariant(id, set) {          // the two switches (kit, rear plates); NOT seg(): a second function of that name would replace the first one everywhere
    var bs = $(id).querySelectorAll('button');
    Array.prototype.forEach.call(bs, function (b) { b.addEventListener('click', function () {
      set(b.getAttribute('data-v')); Array.prototype.forEach.call(bs, function (c) { c.setAttribute('aria-pressed', c === b ? 'true' : 'false'); });
      Object.keys(SEL).forEach(function (k) { if (byId[k] && offVariant(byId[k])) delete SEL[k]; });
      if (st.hover && hidden(st.hover)) { st.hover = null; hideTip(); }
      makeTree(); buildTree(); shown();
    }); });
  }
  segVariant('kitsel', function (v) { KIT = v; parts.forEach(function (p) { if(p.routeGpu)p.g=p.routeGpu[KIT] || p.sourceGpu; }); }); segVariant('rearsel', function (v) { REAR = v; });
  $('edges').addEventListener('change', function () { st.edges = this.checked; dirty(); });
  function bindRange(id, key, fmt) {
    var el = $(id), out = $(id + 'v');
    el.addEventListener('input', function () { st[key] = +el.value; out.textContent = fmt(st[key]); updatePose(); });
    out.textContent = fmt(+el.value);
  }
  bindRange('steer', 'steer', function (v) { return (v > 0 ? 'right ' : v < 0 ? 'left ' : '') + Math.abs(v).toFixed(1) + '°'; });
  bindRange('lean', 'lean', function (v) { return (v > 0 ? 'right ' : v < 0 ? 'left ' : '') + Math.abs(v) + '°'; });
  var seqEl = $('seq'); seqEl.max = NSTEP * 1000;                       // the fold steps and the leaning
  seqEl.addEventListener('input', function () { stop(); st.seq = +seqEl.value / 1000; updatePose(); });
  STEPS.forEach(function (S, i) {
    var b = document.createElement('button'); b.type = 'button'; b.textContent = i + ' ' + S.key; b.setAttribute('aria-pressed', 'false');
    b.addEventListener('click', function () { animateTo(i); }); $('steps').appendChild(b);
  });
  var anim = 0, playing = false;
  function stop() { if (anim) cancelAnimationFrame(anim); anim = 0; playing = false; $('play').textContent = 'PLAY'; }
  function animateTo(target, then) {
    stop(); st.mode = 'fold'; seg('modes', 'fold', setMode); $('pride').hidden = true; $('pfold').hidden = false;
    var from = st.seq, t0 = performance.now(), dur = Math.max(350, Math.abs(target - from) * 1100);
    function step(now) {
      var f = Math.max(0, Math.min(1, (now - t0) / dur)); st.seq = from + (target - from) * f; seqEl.value = Math.round(st.seq * 1000); updatePose();
      if (f < 1) anim = requestAnimationFrame(step); else { anim = 0; if (then) then(); }
    }
    anim = requestAnimationFrame(step);
  }
  $('play').addEventListener('click', function () {
    if (playing) { stop(); return; }
    var start = st.seq >= NSTEP - 0.01 ? 0 : st.seq; st.seq = start; playing = true; $('play').textContent = 'PAUSE';
    var t0 = performance.now(), from = start;
    function step(now) {
      st.seq = Math.max(0, Math.min(NSTEP, from + Math.max(0, now - t0) / 1500)); seqEl.value = Math.round(st.seq * 1000); updatePose();
      if (st.seq < NSTEP && playing) anim = requestAnimationFrame(step); else stop();
    }
    anim = requestAnimationFrame(step);
  });

  // ---------------- HUD ----------------
  var STEP_TEXT = DATA.stepText;
  function hud() {
    if (st.mode === 'ride') {
      $('hudt').textContent = 'RIDING';
      $('huds').innerHTML = 'steer ' + st.steer.toFixed(1) + '° · lean ' + st.lean + '°' + (Math.abs(st.lean) > DATA.leanLimit ? ' · <b>past the ' + DATA.leanLimit + '° ground limit</b>' : '');
    } else {
      var k = Math.max(0, Math.min(NSTEP, Math.floor(st.seq + 1e-6)));
      $('hudt').textContent = k + ' · ' + STEPS[k].key;
      $('huds').textContent = STEP_TEXT[k];
      document.querySelectorAll('#steps button').forEach(function (b, i) { b.setAttribute('aria-pressed', i === k ? 'true' : 'false'); });
    }
  }

  // ---------------- load the geometry ----------------
  function gunzip(bytes) {
    if (typeof DecompressionStream === 'undefined') return Promise.reject(new Error('This browser cannot unpack the model (no DecompressionStream). Use a current Chrome, Safari or Firefox.'));
    return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  }
  function init(buf, sbuf) {
    BLOB = buf;
    var protoG = {};
    Object.keys(DATA.parts.protos).forEach(function (k) { protoG[k] = gpuMesh(DATA.parts.protos[k]); });
    DATA.parts.parts.forEach(function (r) {
      var p = {}; for (var k in r) p[k] = r[k];
      if (r.proto) {
        p.g = protoG[r.proto]; var m = r.m; p.inst = new Float32Array([m[0], m[4], m[8], 0, m[1], m[5], m[9], 0, m[2], m[6], m[10], 0, m[3], m[7], m[11], 1]); p.small = true;
      } else p.g = gpuMesh(r.mesh);
      if(r.harness_meshes){
        p.sourceGpu=p.g;p.routeGpu={};
        Object.keys(r.harness_meshes).forEach(function(kit){p.routeGpu[kit]=gpuMesh(r.harness_meshes[kit]);});
        p.g=p.routeGpu[KIT] || p.sourceGpu;
      }
      if (!p.g) return;
      p.spec = /steel|stainless/.test(p.mat || '') ? 0.5 : /al/.test(p.mat || '') ? 0.32 : 0.1;
      parts.push(p); byId[p.id] = p;
    });
    if (sbuf && DATA.feaMaps) DATA.feaMaps.forEach(function (r) { SMAP[r.part] = gpuStress(r, sbuf); });
    $('loading').hidden = true;
    var pend = DATA.feaPending || [];                                    // a half whose stress run is not of this design has no colours: say so, grey must not read as low stress
    if (pend.length > 1) {
      document.querySelectorAll('#slegend .sl').forEach(function (e) { e.style.display = 'none'; });
      $('slegtxt').textContent = 'stress run pending · grey = not checked yet, not low stress';
    } else if (pend.length) $('slegtxt').textContent += ' · ' + pend[0] + ' half pending: grey = not checked yet';
    bindTree(); card(); setMode('fold'); setCol('material'); applyTheme(); updatePose(); setView('iso');
    window.addEventListener('resize', dirty);
    window.BoardViewer = { poseB: function () { return B; }, measure: { set: setMeasure, state: MS, world: function () { return { a: MS.a && wpt(MS.a), b: MS.b && wpt(MS.b) }; } }, setView: setView, animateTo: animateTo, pick: function (ids, add) { pickParts(parts.filter(function (p) { return ids.indexOf(p.id) >= 0; }), add); }, act: act, shownState: function () { return VS; }, tree: function () { return TREE; }, setCol: setCol, parts: parts, state: st, cam: cam, setSeq: function (v) { st.seq = v; seqEl.value = Math.round(v * 1000); updatePose(); }, setMode: setMode, ready: true };
  }
  var jobs = [gunzip(b64ToBytes(document.getElementById('meshdata').textContent.trim()))];
  var sEl = document.getElementById('stressdata');
  jobs.push(sEl && sEl.textContent.trim() ? gunzip(b64ToBytes(sEl.textContent.trim())) : Promise.resolve(null));
  Promise.all(jobs).then(function (r) { init(r[0], r[1]); }).catch(function (e) { $('loading').textContent = String(e.message || e); });
})();
