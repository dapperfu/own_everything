/* review8.js — the review page (FOLDING_BOARD_V9_FINAL.html): the CAD fills the window; click a part for where to buy it, its technical sheet and its stress. Plain WebGL 1, no libraries.
   A view cube (top right, CSS 3D) turns with the camera: a face, an edge or a corner is that view (flown in 300 ms), dragging it orbits, the house is home.
   The part's icons: hide, transparent (see-through, T), X-ray (every other part a faint ghost, X; Esc leaves), zoom, close.
   Geometry: the CadQuery/OCCT model, tessellated by model/export8.py (quantised, gzip, base64 in the page). Motion: positions from model/kin8.py, saved by page/build8.py (the same ones the
   clash check ran): nothing here moves a part by itself. Stress: fea8.py's surface maps (stress / yield, the envelope of the cases at the lowest clamping) of the runs that count for this
   design only; the panel's numbers are fea8.low_parts' rules, applied in build8.py. Kept from viewer8.js: the GL, the motions, the picking. */
(function () {
  'use strict';
  var DATA = window.BOARD, K = DATA.kin, R = DATA.review, D = Math.PI / 180;
  const PROJECT=DATA.project, PROJECT_ID=PROJECT?.id || 'folding-board', PROJECT_PATH='/p/'+encodeURIComponent(PROJECT_ID)+'/';
  function zUp(){return PROJECT?.upAxis==='Z';}
  function viewToWorld(v){return zUp()?[v[0],-v[2],v[1]]:v;}
  function worldToView(v){return zUp()?[v[0],v[2],-v[1]]:v;}
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  if(PROJECT && /^https?:$/.test(location.protocol)){
    const url=new URL(location.href), saved=url.searchParams.get('study');
    if(saved && /^[a-f0-9]{64}$/.test(saved)){
      const target=new URLSearchParams(url.hash.slice(1));
      if(!target.has('ws'))target.set('ws','analysis');
      if(!target.has('study'))target.set('study',saved);
      url.searchParams.delete('study');url.hash=target.toString();
      history.replaceState(history.state,'',url);
    }
  }
  var HASH = {};
  (location.hash || '').replace(/^#/, '').split('&').forEach(function (kv) { var i = kv.indexOf('='); if (kv) HASH[decodeURIComponent(i < 0 ? kv : kv.slice(0, i))] = i < 0 ? '1' : decodeURIComponent(kv.slice(i + 1)); });

  // ---------------- theme (white by default, a toggle that persists, never the OS setting) ----------------
  var THEME_KEY = 'folding-board-theme';
  var theme = HASH.theme === 'dark' || HASH.theme === 'light' ? HASH.theme : document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
  function cssColor(name, fallback) {                                // a #rrggbb token of the page (workbench8.css) as GL numbers
    var v = getComputedStyle(document.documentElement).getPropertyValue(name).trim(), m = /^#([0-9a-f]{6})$/i.exec(v);
    return m ? [0, 2, 4].map(function (i) { return parseInt(m[1].slice(i, i + 2), 16) / 255; }) : fallback;
  }
  function applyTheme() {
    document.documentElement.setAttribute('data-theme', theme);
    var pal = PAL[theme]; pal.sel = cssColor('--sel', pal.hi); pal.selEdge = cssColor('--sel-edge', pal.selEdge0);          // (10 Dec: the selection's tint and outline are --sel and --sel-edge)
    dirty();
  }
  function setTheme(t) {                                             // (6 Dec) from SETTINGS: light (the default) or dark, remembered
    if (t !== 'light' && t !== 'dark') return; theme = t;
    try { localStorage.setItem(THEME_KEY, theme); } catch (e) { /* storage blocked: this visit only */ }
    applyTheme();
  }
  var PAL = {
    light: { bg: [1, 1, 1], minor: [0.925, 0.93, 0.935], major: [0.85, 0.855, 0.865], sky: [1, 1, 1], ground: [0.6, 0.59, 0.57], hi: [1.0, 0.8, 0.08], edge: [0.08, 0.085, 0.09], edgeA: 0.5, shadow: [0, 0, 0, 0.08], grey: [0.78, 0.79, 0.8], ink: [0.07, 0.07, 0.08], pulse: [1.0, 0.42, 0.04], mark: [0.16, 0.45, 0.95], hiLine: [0.95, 0.55, 0.0], ghost: [0.5, 0.52, 0.56], ghostA: 0.1, ghostEdge: [0.25, 0.27, 0.3], ghostE: 0.32 },
    dark: { bg: [0.059, 0.063, 0.071], minor: [0.12, 0.125, 0.135], major: [0.19, 0.2, 0.215], sky: [0.86, 0.88, 0.92], ground: [0.26, 0.26, 0.28], hi: [1.0, 0.8, 0.2], edge: [0.0, 0.0, 0.0], edgeA: 0.7, shadow: [0, 0, 0, 0.4], grey: [0.32, 0.33, 0.35], ink: [0.9, 0.91, 0.92], pulse: [1.0, 0.5, 0.15], mark: [0.35, 0.62, 1.0], hiLine: [1.0, 0.8, 0.2], ghost: [0.72, 0.74, 0.78], ghostA: 0.05, ghostEdge: [0.72, 0.74, 0.78], ghostE: 0.14 }
  };

  PAL.light.cap = [0.42, 0.47, 0.55]; PAL.dark.cap = [0.52, 0.57, 0.65];          // (a section's cut faces)
  PAL.light.sel = [1, 0.824, 0.102]; PAL.light.selEdge = PAL.light.selEdge0 = [0.541, 0.392, 0]; PAL.dark.sel = [1, 0.8, 0.2]; PAL.dark.selEdge = PAL.dark.selEdge0 = [1, 0.8, 0.2];          // (--sel, --sel-edge)

  // ---------------- kinematics (model/kin8.py) ----------------
  function rotAxis(p, u, ang) {
    var l = Math.hypot(u[0], u[1], u[2]), x = u[0] / l, y = u[1] / l, z = u[2] / l, a = ang * D, c = Math.cos(a), s = Math.sin(a), t = 1 - c;
    var Rm = [c + x * x * t, x * y * t - z * s, x * z * t + y * s, y * x * t + z * s, c + y * y * t, y * z * t - x * s, z * x * t - y * s, z * y * t + x * s, c + z * z * t];
    var M = new Float32Array(16);   // column-major
    M[0] = Rm[0]; M[1] = Rm[3]; M[2] = Rm[6]; M[4] = Rm[1]; M[5] = Rm[4]; M[6] = Rm[7]; M[8] = Rm[2]; M[9] = Rm[5]; M[10] = Rm[8]; M[15] = 1;
    M[12] = p[0] - (Rm[0] * p[0] + Rm[1] * p[1] + Rm[2] * p[2]); M[13] = p[1] - (Rm[3] * p[0] + Rm[4] * p[1] + Rm[5] * p[2]); M[14] = p[2] - (Rm[6] * p[0] + Rm[7] * p[1] + Rm[8] * p[2]);
    return M;
  }
  function trans(x, y, z) { var M = ident(); M[12] = x; M[13] = y; M[14] = z; return M; }
  function ident() { var M = new Float32Array(16); M[0] = M[5] = M[10] = M[15] = 1; return M; }
  function mul(a, b) { var o = new Float32Array(16); for (var i = 0; i < 4; i++) for (var j = 0; j < 4; j++) { var s = 0; for (var k = 0; k < 4; k++) s += a[k * 4 + j] * b[i * 4 + k]; o[i * 4 + j] = s; } return o; }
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
    if (s.spin) (K.mech || []).forEach(function (j) { if (j.type === 'spin') j.bodies.forEach(function (b, i) { if (B[b]) B[b] = mul(B[b], rotAxis(j.axles[i], j.axis, -s.spin)); }); });          // (in the wheel's own frame)
    var World = mul(rotAxis([0, 0, 0], [1, 0, 0], s.lean || 0), rotAxis([K.XH, K.Y0, 0], [0, 0, 1], (s.fold || 0) / 2));   // lifted by the grip: both halves swing
    World = mul(World, rotAxis([0, K.Y0, 0], [0, 0, 1], K.LEAN.tilt * (s.tilt || 0)));                                     // folded: leaned back onto its feet (about the rear axle)
    for (var k in B) B[k] = mul(World, B[k]);
    return B;
  }
  // the fold slider: riding (0) to folded (1), through the saved frames up to the end of the FOLD step (latch, wheel out, twist, fold), evenly by frame
  var FOLD_END=foldEnd();
  function foldEnd() {
    for (var i = 0; i < K.steps.length; i++) if (K.steps[i].key === 'FOLD') return K.steps[i].from + K.steps[i].n - 1;
    var m = 0; K.fold.forEach(function (v, j) { if (v > K.fold[m]) m = j; }); return m;
  }
  function seqState(x) {                                             // any frame of the sequence (a fraction between two)
    var n = K.fold.length - 1; x = Math.max(0, Math.min(n, x)); var a = Math.floor(x), b = Math.min(a + 1, n), g = x - a;
    return { frame: x, fold: K.fold[a] * (1 - g) + K.fold[b] * g, tilt: K.tilt[a] * (1 - g) + K.tilt[b] * g };
  }

  // ---------------- GL ----------------
  var cv = $('cv');
  var gl = cv.getContext('webgl', { antialias: true, preserveDrawingBuffer: true, alpha: false, stencil: true });          // opaque: blended ghosts and edges must not let the page show through
  if (!gl) { $('nogl').hidden = false; $('loading').hidden = true; return; }
  var uintExt = gl.getExtension('OES_element_index_uint');
  var VS = [
    'attribute vec3 aP; attribute vec3 aN; attribute float aS;',
    'uniform mat4 uVP; uniform mat4 uM; uniform float uQ; uniform float uShadow; uniform vec3 uL; uniform vec3 uUp;',
    'varying vec3 vN; varying vec3 vW; varying float vS;',
    'void main(){ vec3 p = (uM * vec4(aP * uQ, 1.0)).xyz;',
    '  if (uShadow > 0.5) { p -= uL * dot(p,uUp) / dot(uL,uUp); p += 0.3 * uUp; }',
    '  vN = (uM * vec4(aN, 0.0)).xyz; vW = p; vS = aS; gl_Position = uVP * vec4(p, 1.0); }'
  ].join('\n');
  var FS = [
    'precision highp float;',
    'varying vec3 vN; varying vec3 vW; varying float vS;',
    'uniform vec3 uColor; uniform float uAlpha; uniform vec3 uEye; uniform vec3 uL; uniform vec3 uUp; uniform float uShadow; uniform vec4 uShadowCol;',
    'uniform float uHi; uniform float uHiAmt; uniform vec3 uHiCol; uniform vec3 uSky; uniform vec3 uGround; uniform float uUnlit; uniform float uSpec; uniform float uStress;',
    'uniform vec4 uClip; uniform float uCap; uniform vec3 uCapCol; uniform float uHiMin;',
    'vec3 ramp(float t){ t = clamp(t, 0.0, 1.0);',
    '  vec3 c0 = vec3(0.17,0.36,0.75), c1 = vec3(0.16,0.66,0.62), c2 = vec3(0.62,0.80,0.24), c3 = vec3(0.98,0.73,0.12), c4 = vec3(0.86,0.20,0.14);',
    '  if (t < 0.25) return mix(c0, c1, t / 0.25); if (t < 0.5) return mix(c1, c2, (t - 0.25) / 0.25); if (t < 0.75) return mix(c2, c3, (t - 0.5) / 0.25); return mix(c3, c4, (t - 0.75) / 0.25); }',
    'void main(){',
    '  if (dot(vW, uClip.xyz) > uClip.w) discard;',
    '  if (uShadow > 0.5) { gl_FragColor = uShadowCol; return; }',
    '  if (uUnlit > 0.5) { gl_FragColor = vec4(uColor, uAlpha); return; }',
    '  if (uCap > 0.5 && !gl_FrontFacing) { gl_FragColor = vec4(uCapCol, uAlpha); return; }',
    '  vec3 N = normalize(vN); if (!gl_FrontFacing) N = -N;',
    '  vec3 V = normalize(uEye - vW); vec3 L = normalize(uL); vec3 L2 = normalize(vec3(-0.6, 0.35, -0.5));',
    '  float k = max(dot(N, L), 0.0); float f = max(dot(N, L2), 0.0);',
    '  vec3 hemi = mix(uGround, uSky, 0.5 + 0.5 * dot(N,uUp));',
    '  float sp = pow(max(dot(N, normalize(L + V)), 0.0), 40.0) * uSpec;',
    '  vec3 base = uStress > 0.5 ? ramp(vS) : uColor;',
    '  vec3 c = base * (hemi * 0.5 + k * 0.6 + f * 0.22) + vec3(sp);',
    '  if (uHi > 0.5) { float a = uHiAmt; if (uHiMin > 0.0) a = max(a, min(0.75, uHiMin / max(length(uHiCol - c), 0.001))); c = mix(c, uHiCol, a); }',          // (the selection: at least 40 %, more on a colour near --sel, so the change always reads)
    '  gl_FragColor = vec4(c, uAlpha); }'
  ].join('\n');
  var FS_PICK = 'precision highp float; varying vec3 vW; uniform vec3 uPick; uniform vec4 uClip; void main(){ if (dot(vW, uClip.xyz) > uClip.w) discard; gl_FragColor = vec4(uPick, 1.0); }';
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

  // ---------------- meshes ----------------
  var BLOB = null, QS = DATA.parts.qs;
  function gpuMesh(rec, source, quantum=QS) {
    source=source||BLOB;
    var o = rec.off, nv = rec.nv, nt = rec.nt;
    var pos = new Int16Array(source, o, nv * 3); o += nv * 6; o += (4 - o % 4) % 4;
    var nrm = new Int8Array(source, o, nv * 3); o += nv * 3; o += (4 - o % 4) % 4;
    var idx = rec.big ? new Uint32Array(source, o, nt * 3) : new Uint16Array(source, o, nt * 3); o += nt * 3 * (rec.big ? 4 : 2); o += (4 - o % 4) % 4;
    var ec = new Uint16Array(source, o, rec.ne); o += rec.ne * 2; o += (4 - o % 4) % 4;
    var ep = new Int16Array(source, o, rec.nep * 3);
    if (rec.big && !uintExt) return null;
    var g = { nv: nv, nt: nt, big: rec.big, pos: pos, idx: idx, q: quantum };          // pos / idx: views on the blob, for drawing on the model (q: their quantum, mm)
    g.vb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.vb); gl.bufferData(gl.ARRAY_BUFFER, pos, gl.STATIC_DRAW);
    g.nb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.nb); gl.bufferData(gl.ARRAY_BUFFER, nrm, gl.STATIC_DRAW);
    g.ib = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, g.ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, idx, gl.STATIC_DRAW);
    var nseg = 0, k, d; for (k = 0; k < ec.length; k++) nseg += Math.max(0, ec[k] - 1);          // feature edges -> GL_LINES pairs
    if (nseg) {
      var lp = new Int16Array(nseg * 6), w = 0, r = 0;
      for (k = 0; k < ec.length; k++) { for (var j = 0; j < ec[k] - 1; j++) { for (d = 0; d < 6; d++) lp[w++] = ep[(r + j) * 3 + d]; } r += ec[k]; }
      g.eb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.eb); gl.bufferData(gl.ARRAY_BUFFER, lp, gl.STATIC_DRAW); g.ne = nseg * 2;
    }
    var lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];                                          // exact bounds: the camera fit and the technical sheet's size
    for (k = 0; k < nv; k++) for (d = 0; d < 3; d++) { var v = pos[k * 3 + d] * quantum; if (v < lo[d]) lo[d] = v; if (v > hi[d]) hi[d] = v; }
    g.lo = lo; g.hi = hi;
    return g;
  }
  function bindMesh(g) {
    gl.bindBuffer(gl.ARRAY_BUFFER, g.vb); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.SHORT, false, 6, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, g.nb); gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.BYTE, true, 3, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, g.ib);
  }
  function drawTris(g) { bindMesh(g); gl.drawElements(gl.TRIANGLES, g.nt * 3, g.big ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT, 0); }
  function floatMesh(V,F){                                            // (9 Dec) a mesh from float vertices and triangles (the wiring chapter's tubes and boxes), in gpuMesh's quantised layout
    const nv=V.length/3,nt=F.length/3,big=nv>65535;if(big && !uintExt)return null;
    const pos=new Int16Array(nv*3),nrm=new Int8Array(nv*3),acc=new Float32Array(nv*3),lo=[1e9,1e9,1e9],hi=[-1e9,-1e9,-1e9];
    for(let i=0;i<nv*3;i++){pos[i]=Math.max(-32767,Math.min(32767,Math.round(V[i]/QS)));const d=i%3;lo[d]=Math.min(lo[d],pos[i]*QS);hi[d]=Math.max(hi[d],pos[i]*QS);}
    for(let t=0;t<nt;t++){
      const a=3*F[3*t],b=3*F[3*t+1],c=3*F[3*t+2];
      const u=[V[b]-V[a],V[b+1]-V[a+1],V[b+2]-V[a+2]],v=[V[c]-V[a],V[c+1]-V[a+1],V[c+2]-V[a+2]];
      const n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
      for(const k of [a,b,c])for(let d=0;d<3;d++)acc[k+d]+=n[d];
    }
    for(let k=0;k<nv;k++){const l=Math.hypot(acc[3*k],acc[3*k+1],acc[3*k+2])||1;for(let d=0;d<3;d++)nrm[3*k+d]=Math.round(127*acc[3*k+d]/l);}
    const idx=big?new Uint32Array(F):new Uint16Array(F),g={nv,nt,big,pos,idx,lo,hi,q:QS};
    g.vb=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,g.vb);gl.bufferData(gl.ARRAY_BUFFER,pos,gl.STATIC_DRAW);
    g.nb=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,g.nb);gl.bufferData(gl.ARRAY_BUFFER,nrm,gl.STATIC_DRAW);
    g.ib=gl.createBuffer();gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,g.ib);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,idx,gl.STATIC_DRAW);
    return g;
  }
  function tubeGeometry(flat,r,sides=12){                             // a closed tube along a centre line (wiring_guide.tube: rings carried along without twisting)
    const P=[];for(let i=0;i+2<flat.length;i+=3){const q=[flat[i],flat[i+1],flat[i+2]];if(!P.length || Math.hypot(...sub(q,P.at(-1)))>1e-6)P.push(q);}
    if(P.length<2)return null;
    const d=P.slice(1).map((q,i)=>nrm(sub(q,P[i]))),T=P.map((_,i)=>nrm(i===0?d[0]:i===P.length-1?d.at(-1):addv(d[i-1],d[i],1)));
    let n=nrm(cross(T[0],Math.abs(T[0][0])<.9?[1,0,0]:[0,1,0]));const V=[],F=[];
    P.forEach((p,k)=>{
      if(k){n=nrm(addv(n,T[k],-dot(n,T[k])));}
      const b=cross(T[k],n);
      for(let j=0;j<sides;j++){const a=2*Math.PI*j/sides,c=Math.cos(a),s=Math.sin(a);V.push(p[0]+r*(c*n[0]+s*b[0]),p[1]+r*(c*n[1]+s*b[1]),p[2]+r*(c*n[2]+s*b[2]));}
    });
    const first=P.length*sides;V.push(...P[0],...P.at(-1));
    for(let k=0;k+1<P.length;k++)for(let j=0;j<sides;j++){const a=k*sides+j,b=k*sides+(j+1)%sides;F.push(a,b,b+sides,a,b+sides,a+sides);}
    const e=(P.length-1)*sides;for(let j=0;j<sides;j++)F.push(first,(j+1)%sides,j,first+1,e+j,e+(j+1)%sides);
    return [V,F];
  }
  function boxGeometry(lo,hi){                                        // four corners per face: flat faces
    const V=[],F=[],c=i=>[(i&1?hi:lo)[0],(i&2?hi:lo)[1],(i&4?hi:lo)[2]];
    for(const q of [[0,2,3,1],[4,5,7,6],[0,1,5,4],[2,6,7,3],[0,4,6,2],[1,3,7,5]]){const o=V.length/3;q.forEach(i=>V.push(...c(i)));F.push(o,o+1,o+2,o,o+2,o+3);}
    return [V,F];
  }
  function drawEdges(g) {
    if (!g.eb) return;
    gl.bindBuffer(gl.ARRAY_BUFFER, g.eb); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.SHORT, false, 6, 0);
    gl.disableVertexAttribArray(1); gl.vertexAttrib3f(1, 0, 1, 0);
    gl.drawArrays(gl.LINES, 0, g.ne);
  }

  // ---------------- stress maps: one per part of a run that counts; flat triangles, so any winding shades right ----------------
  var SM = { front: {}, rear: {}, plain: {} };
  function gpuStress(rec, buf) {
    var o = rec.off, nv = rec.nv, nt = rec.nt;
    var pos = new Int16Array(buf, o, nv * 3); o += nv * 6; o += (4 - o % 4) % 4;
    var s8 = new Uint8Array(buf, o, nv); o += nv; o += (4 - o % 4) % 4;
    if (rec.big && !uintExt) return null;
    var idx = rec.big ? new Uint32Array(buf, o, nt * 3) : new Uint16Array(buf, o, nt * 3);
    var P = new Int16Array(nt * 9), N = new Int8Array(nt * 9), S = new Uint8Array(nt * 3);
    for (var t = 0; t < nt; t++) {
      var a = idx[t * 3], b = idx[t * 3 + 1], c = idx[t * 3 + 2];
      var ux = pos[b * 3] - pos[a * 3], uy = pos[b * 3 + 1] - pos[a * 3 + 1], uz = pos[b * 3 + 2] - pos[a * 3 + 2];
      var vx = pos[c * 3] - pos[a * 3], vy = pos[c * 3 + 1] - pos[a * 3 + 1], vz = pos[c * 3 + 2] - pos[a * 3 + 2];
      var nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx, l = Math.hypot(nx, ny, nz) || 1, vs = [a, b, c];
      for (var k = 0; k < 3; k++) {
        var v = vs[k], w = t * 9 + k * 3;
        P[w] = pos[v * 3]; P[w + 1] = pos[v * 3 + 1]; P[w + 2] = pos[v * 3 + 2];
        N[w] = Math.round(127 * nx / l); N[w + 1] = Math.round(127 * ny / l); N[w + 2] = Math.round(127 * nz / l);
        S[t * 3 + k] = s8[v];
      }
    }
    var g = { n: nt * 3 };
    g.vb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.vb); gl.bufferData(gl.ARRAY_BUFFER, P, gl.STATIC_DRAW);
    g.nb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.nb); gl.bufferData(gl.ARRAY_BUFFER, N, gl.STATIC_DRAW);
    g.sb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, g.sb); gl.bufferData(gl.ARRAY_BUFFER, S, gl.STATIC_DRAW);
    return g;
  }
  function drawStress(sm) {
    var U = PR.u;
    gl.uniform1f(U.uStress, 1); gl.uniform1f(U.uHi, 0); gl.uniform1f(U.uSpec, 0.15);
    if(sm.world){gl.uniform1f(U.uQ,1);gl.uniformMatrix4fv(U.uM,false,ident());}
    gl.bindBuffer(gl.ARRAY_BUFFER, sm.vb); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, sm.world?gl.FLOAT:gl.SHORT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, sm.nb); gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.BYTE, true, 3, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, sm.sb); gl.enableVertexAttribArray(2); gl.vertexAttribPointer(2, 1, sm.world?gl.FLOAT:gl.UNSIGNED_BYTE, !sm.world, 0, 0);
    gl.drawArrays(gl.TRIANGLES, 0, sm.n);
    if(sm.world)gl.uniform1f(U.uQ,QS);
    gl.disableVertexAttribArray(2); gl.vertexAttrib1f(2, 0); gl.uniform1f(U.uStress, 0);
  }

  // ---------------- parts ----------------
  var parts = [], byId = {};
  var st = { u: 0, x: 0, steer: 0, spin: 0, col: 'material', hover: null, edges: true, ortho: false, style: 'shaded', view: '', disp: 'shaded' };
  // (10 Dec, UX lane A) ONE selection: an ordered list of parts, the first is the primary. Every surface (tree, canvas, Find, BOM, Drawings,
  // Manufacturing, Assembly, the agent) reads it and writes it only through chooseParts(list, mode). Selecting never moves the camera, never
  // changes what is hidden, transparent, X-rayed or isolated, never opens a panel and never switches workspace.
  let selectedParts=[],reviewCopies=[],nextCopy=1,groupOffset=[0,0,0];
  const viewUndo=[],viewRedo=[],ownRevisions=new Set();
  let historyCommands=null;
  function sceneParts(){
    if(AS && AS.wiringParts?.length)return parts.concat(AS.wiringParts);
    return WS==='design' && reviewCopies.length ? parts.concat(reviewCopies) : parts;
  }
  const wiringCache=new WeakMap();
  function wiringParts(key){                                         // (9 Dec) the wiring chapter's wires (tubes in their colours) and the parts the model lacks (boxes), per guide variant
    const spec=DATA.assembly?.story?.wiring?.[key];
    if(!spec)return [];
    const hit=wiringCache.get(spec);if(hit && hit.qs===QS)return hit.list;
    const list=[];
    for(const [id,w] of Object.entries(spec.wires||{})){
      const geo=tubeGeometry(w.pts,w.r),g=geo && floatMesh(...geo);
      if(g)list.push({id,base:id,name:'Wire '+w.id,g,spec:.45,naturalColor:w.color,pseudo:true,wire:w});
    }
    for(const [id,b] of Object.entries(spec.boxes||{})){
      const g=floatMesh(...boxGeometry(b.box[0],b.box[1]));
      if(g)list.push({id,base:id,name:b.id,g,spec:.2,naturalColor:b.color,pseudo:true});
    }
    wiringCache.set(spec,{qs:QS,list});return list;
  }
  function dropWiringParts(){if(AS)for(const p of AS.wiringParts||[])if(byId[p.id]===p)delete byId[p.id];}
  var HID = {}, TR = {}, SELP = null, XR = null, XRS = false, ISO = {}, NISO = 0, PULSE = {}, HOOKS = [], MARK = {}, CHG = {}, TIPX = null, XSET = null, BYB = {}, POSEV = 0;
  // XSET: the parts in X-ray (X on the selection, or a work picture's parts: every other part a faint ghost); BYB: parts by base id; POSEV: counts pose and preview changes
  // HID: hidden by hand (H); TR: transparent (T); SELP: the primary selected part (selectedParts[0]); XR: one part shown alone (SHOW ITS STRESS, a feature's body), XRS: with its stress;
  // ISO: isolated parts; PULSE: parts with recent work (by base id, they pulse); HOOKS: after-frame hooks; MARK, CHG: changed since the owner's review (a fixed tint, what changed);
  // TIPX: the work dashboard's second line for a part's tooltip (who works on it and what)
  var KIT = 'mine', REAR = 'frame';                                  // the switches: your parts or the public kit's; the rear plates with the frame or plain
  // (12 Dec, the public example) DATA.edition (work/example_edition.py): the kits the example offers (one kit: no kit switch anywhere) and the rear plates shown first
  var EDITION = !PROJECT && DATA.edition || null, KITS = EDITION && EDITION.kits && EDITION.kits.length ? EDITION.kits.slice() : ['mine', 'public'];
  KIT = KITS[0]; if (EDITION && (EDITION.rear === 'plain' || EDITION.rear === 'frame')) REAR = EDITION.rear;
  var DECK = { deck_r: 1, deck_f: 1, foam: 1, griptape: 1 };
  var AS = null;
  function offVariant(p) { return (p.kit && p.kit !== KIT) || (p.rear && p.rear !== REAR); }
  function onPrepBench() { return AS && AS.op && AS.op.benchPrep && AS.op.prepare && AS.amount>.45 && !AS.contact; }
  function hidden(p,detail) {
    if(railZero && p===railBody)return true;
    if(AS){
      if(!AS.show.has(p.id) || offVariant(p))return true;
      // The detail isolates the packet; the main camera sees it on the same insertion path.
      if(detail && onPrepBench())return !AS.active.has(p.id);
      if(detail)return !AS.active.has(p.id) && !AS.mates.has(p.id);
      return false;
    }
    if(WS==='manufacturing' || (showStudyField() && studyField))return offVariant(p);
    return !!HID[p.id] || offVariant(p) || (NISO>0 && !ISO[p.id]) || (st.col==='stress' && p.bom==='griptape');
  }
  function isDeck(p) { return !!(DECK[p.bom] || (p.proto && /fhcs_M5x20/.test(p.proto))); }
  const appearanceDocument={
    project:PROJECT_ID, revision:PROJECT?.revision ?? null, design:R.design ?? null,
    signature:DATA.assembly?.cadSignature ?? null
  };
  function sameAppearanceDocument(doc){
    return doc && Object.keys(appearanceDocument).every(key=>doc[key]===appearanceDocument[key]);
  }
  const embeddedAppearance=JSON.parse(document.getElementById('cad-appearance')?.textContent || 'null');
  let publishedColors=sameAppearanceDocument(embeddedAppearance) ? embeddedAppearance.colors : {};
  function applyAppearance(doc){
    if(!sameAppearanceDocument(doc) || !doc.colors || typeof doc.colors!=='object')return;
    publishedColors=doc.colors;
    if(menuRow && !componentMenu.hidden)refreshMenuColors();
    dirty();
  }
  const colorKey='cad-component-colors/'+PROJECT_ID;
  const swatchPattern=/^#[0-9a-f]{6}$/i;
  function readColors(){
    const colors=new Map();
    try{
      const data=JSON.parse(localStorage.getItem(colorKey) || '{}');
      for(const [id,value] of Object.entries(data))if(typeof value==='string' && swatchPattern.test(value))colors.set(id,value);
    }catch{}
    return colors;
  }
  let colorOverrides=readColors();
  function naturalColor(p){
    return publishedColors[p.reviewSource || p.id] || p.naturalColor || p.color || [.60,.61,.62];
  }
  function overrideOf(p){return p.reviewSource && Object.hasOwn(p,'reviewColor') ? p.reviewColor : colorOverrides.get(p.reviewSource || p.id);}
  function componentColor(p){
    const hex=overrideOf(p);
    return hex ? [1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255) : naturalColor(p);
  }
  function hexColor(rgb){return '#'+rgb.map(v=>Math.round(255*Math.max(0,Math.min(1,v))).toString(16).padStart(2,'0')).join('');}
  function setComponentColors(list,hex){
    if(hex && !swatchPattern.test(hex))return;
    // Merge current preferences so disjoint changes from another open tab survive.
    try{if(localStorage.getItem(colorKey)!==null)colorOverrides=readColors();}catch{}
    for(const p of list){
      if(p.reviewSource){p.reviewColor=hex;continue;}
      if(hex)colorOverrides.set(p.id,hex);else colorOverrides.delete(p.id);
    }
    try{localStorage.setItem(colorKey,JSON.stringify(Object.fromEntries(colorOverrides)));}catch{}
    dirty();
  }
  window.addEventListener('storage',e=>{if(e.key===colorKey || e.key===null){colorOverrides=readColors();if(menuRow && !componentMenu.hidden)refreshMenuColors();dirty();}});
  function partColor(p) { if(AS && (p.wire || AS.elecFocus))return AS.wireColor?.[p.id] || (p.wire ? p.naturalColor : componentColor(p));          // (11 Dec) the guide's Electronics (wiring.js): each circuit in its colour, its parts in theirs
    if(SEL.has(p))return componentColor(p); if(WS==='manufacturing')return printParts.has(p.id)?[.95,.31,.095]:componentColor(p); if (WS==='assembly' && AS && AS.op && p.id===(AS.contact ? AS.contact.obstacle : AS.op.obstruction)) return [0.20,0.46,0.78]; if (AS && AS.op && (AS.op.mode==='overview' || AS.op.materialView) && !AS.contact) return componentColor(p); if (AS && AS.active){if(AS.active.has(p.id) || AS.op?.preloadCarrier===p.id){
      var wi=washerPhase(AS.op,AS.amount);if(wi>=0 && AS.op.prepare[wi].id===p.id)return [1,.43,.075];
      return [.95,.31,.095];} if(AS.mates && AS.mates.has(p.id))return [0.55,0.61,0.65]; return [0.74,0.78,0.80];} return st.col === 'stress' ? PAL[theme].grey : componentColor(p); }
  var IN = { front: {}, rear: {}, plain: {} };                       // the parts of each run (this design's fingerprints: also for a run that does not count yet)
  Object.keys(IN).forEach(function (k) { ((R.runs[k] || {}).names || []).forEach(function (n) { IN[k][n] = 1; }); });
  function stressKey(p) {
    var n = p.id.split('@')[0];
    if (IN.front[n]) return { run: 'front', name: n };
    var r = REAR === 'plain' ? 'plain' : 'rear';
    return IN[r][n] ? { run: r, name: n } : null;
  }
  function mapOf(p) {
    if(railOpen && p===railBody)return null;
    var k=stressKey(p);if(!k)return null;
    if(WS==='analysis' && LDS){
      var c=lcase(),v=c && viewRun(c);          // (12 Dec: a named run shown: its own map, while the loads are its loads)
      if(!c || !CM || CM.id!==c.id || !caseRuns(c).includes(k.run) || (CM.run||'')!==(v?v.run:'') || (!v && editedLoads(c)))return null;
      return CM.maps[k.run]?.[k.name] || null;
    }
    return SM[k.run][k.name] || null;
  }

  // ---------------- camera ----------------
  var cam = { yaw: 36 * D, pitch: 22 * D, dist: 2200, target: [450, 140, 0], fov: 32 * D }, VP = null;
  var LIGHT = [0.42, 0.85, 0.32];
  function persp(fovy, aspect, n, f) { var t = 1 / Math.tan(fovy / 2), m = new Float32Array(16); m[0] = t / aspect; m[5] = t; m[10] = (f + n) / (n - f); m[11] = -1; m[14] = 2 * f * n / (n - f); return m; }
  function sub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
  function cross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
  function nrm(a) { var l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; }
  function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  function lookAt(e, c, u) { var z = nrm(sub(e, c)), x = nrm(cross(u, z)), y = cross(z, x); return new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, e), -dot(y, e), -dot(z, e), 1]); }
  function gridBuf(step, skip) {
    var a = [], Rg = 1500;
    for (var x = -Rg; x <= Rg; x += step) { if (skip && x % skip === 0) continue; a.push(x + 450, 0, -Rg, x + 450, 0, Rg, -Rg + 450, 0, x, Rg + 450, 0, x); }
    var b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(a), gl.STATIC_DRAW); return { b: b, n: a.length / 3 };
  }
  var GRID_MINOR = gridBuf(50, 250), GRID_MAJOR = gridBuf(250, 0), BOARD_GRID = [GRID_MINOR, GRID_MAJOR]; BOARD_GRID.ext = [-1050, 1950, -1500, 1500];          // (ext: the grid's x and z range)
  // A project's floor grid follows its model (8 Dec: a 30 mm part sat on the board's 1.5 m grid of 50 mm squares, seen as stray lines).
  var projectGridKey = '', projectGrid = null;
  function gridLines(step, skip, R, cx, cz) {
    var a = [], n = Math.ceil(R / step);
    for (var i = -n; i <= n; i++) { var x = i * step; if (skip && Math.abs(Math.round(x / skip) * skip - x) < step * 1e-6) continue; a.push(cx + x, 0, cz - R, cx + x, 0, cz + R, cx - R, 0, cz + x, cx + R, 0, cz + x); }
    var b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(a), gl.STATIC_DRAW); return { b: b, n: a.length / 3 };
  }
  function floorGrid() {
    if (!PROJECT) return BOARD_GRID;
    var key = POSEV + ':' + parts.length;
    if (key !== projectGridKey) {
      projectGridKey = key; var b = parts.length ? bounds(parts, false, true) : null;
      if (!b || !(b.hi[0] > b.lo[0])) projectGrid = null;
      else {
        var size = Math.max(b.hi[0] - b.lo[0], b.hi[1] - b.lo[1], b.hi[2] - b.lo[2], 1), raw = size / 8, mag = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / mag;
        var minor = (f < 1.5 ? 1 : f < 3.5 ? 2 : f < 7.5 ? 5 : 10) * mag, major = minor * 5, R = Math.ceil(size * 1.5 / major) * major;
        var cx = Math.round((b.lo[0] + b.hi[0]) / 2 / major) * major, cyz = zUp() ? -(b.lo[1] + b.hi[1]) / 2 : (b.lo[2] + b.hi[2]) / 2, cz = Math.round(cyz / major) * major;
        if (projectGrid) projectGrid.forEach(function (g) { gl.deleteBuffer(g.b); });
        projectGrid = [gridLines(minor, major, R, cx, cz), gridLines(major, 0, R, cx, cz)]; projectGrid.ext = [cx - R, cx + R, cz - R, cz + R];
      }
    }
    return projectGrid || BOARD_GRID;
  }
  // (10 Dec) the floor's two world axes through the origin, where the grid reaches them, coloured like the triad: X red, the other floor axis green (Y, a Z-up
  // project) or blue (Z). In the grid's own plane (y = 0 before a Z-up turn), so drawn with the grid's matrix.
  var axesBuf = null, axesKey = '';
  function floorAxes(FG) {
    var e = FG.ext, key = e ? e.join() : ''; if (!e) return null;
    if (key !== axesKey) {
      axesKey = key; if (axesBuf) gl.deleteBuffer(axesBuf.b);
      var a = [], n = [];
      if (e[2] <= 0 && e[3] >= 0) { a.push(e[0], 0, 0, e[1], 0, 0); n.push(0); }
      if (e[0] <= 0 && e[1] >= 0) { a.push(0, 0, e[2], 0, 0, e[3]); n.push(1); }
      var b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(a.length ? a : [0, 0, 0, 0, 0, 0]), gl.STATIC_DRAW); axesBuf = { b: b, axes: n };
    }
    return axesBuf;
  }
  function hexRGB(h) { return [1, 3, 5].map(function (i) { return parseInt(h.slice(i, i + 2), 16) / 255; }); }

  // ---------------- pose ----------------
  var B = poses({}), cur = {};
  function state() { var s = st.x > 0 || !st.steer ? seqState(st.x) : { steer: st.steer }; s.spin = st.spin; return s; }
  function updatePose() {
    cur = state(); B = poses(cur); POSEV++;
    if (parts.length && (cur.fold || 0) > 0.01) {          // folding swings both halves about the grip: lift so the lowest point stays on the floor
      var lo = 1e9;
      parts.forEach(function (p) {
        if (p.small || p.bom === 'wiring') return;
        var M = p.inst ? mul(B[p.body],p.inst) : B[p.body], g = p.g;
        if (p.body === 'rwheel' || p.body === 'fwheel') { var cx = p.body === 'rwheel' ? 0 : K.W; lo = Math.min(lo, M[1] * cx + M[5] * K.Y0 + M[13] - K.Y0); return; }
        for (var i = 0; i < 8; i++) {
          var c = [(i & 1 ? g.hi : g.lo)[0], (i & 2 ? g.hi : g.lo)[1], (i & 4 ? g.hi : g.lo)[2]];
          lo = Math.min(lo, M[1] * c[0] + M[5] * c[1] + M[9] * c[2] + M[13]);
        }
      });
      if (lo < 0) { var T = trans(0, -lo, 0); for (var k in B) B[k] = mul(T, B[k]); }
    }
    dirty();
  }
  function washerPhase(op,amount){
    var rings=op.prepare || [];if(!rings.length || amount<=.45)return -1;
    return Math.min(rings.length-1,Math.floor((1-amount)/.55*rings.length));
  }
  function phaseLabel(op,amount){
    var index=washerPhase(op,amount);
    if(index>=0)return 'Bench · Load washer '+(index+1)+' of '+op.prepare.length+(op.prepareEach?' · on each of the '+op.prepareEach+' screws':'');
    return amount>0?'2 · Insert loaded fastener':'Fastener seated';
  }
  function partM(p,detail) { if (AS) {
    var m=AS.op && AS.active.has(p.id) && AS.op.offset, base=p.inst || AS.identity;
    if (AS.setup && DATA.assembly.hingeBodies[p.id]) base=mul(AS.setup[p.body],base);
    var inspect=AS.contact ? AS.contact.displayOffset : AS.op?.inspectionOffset;
    if(inspect && AS.active.has(p.id))return mul(trans(inspect[0],inspect[1],inspect[2]),base);
    if (!m || !AS.amount) return base;
    var turn=AS.op.turn;
    if (turn) {
      var distance=Math.min(turn.depth,Math.hypot(m[0],m[1],m[2])*AS.amount);
      base=mul(rotAxis(turn.centre,turn.axis,360*distance/turn.pitch),base);
    }
    var pos=AS.travel.position,rings=AS.op.prepare;
    const own=AS.op.offsets?.[p.id];          // (9 Dec) a mirrored pair: each part along its own approach
    if(own && !AS.op.waypoints){const k=Math.hypot(pos[0],pos[1],pos[2])/Math.max(1e-9,Math.hypot(...AS.op.offset));pos=own.map(v=>v*k);}
    if(rings && AS.amount>.45 && (detail || !AS.op.prepOffStation)){
      var index=rings.findIndex(r=>r.id===p.id);
      if(index>=0)pos=addv(pos,rings[index].fromTip,washerRemaining(rings,index,AS.amount));
    }
    return mul(trans(pos[0],pos[1],pos[2]),base);
  } var A = WS==='design' && NADJ && ADJM[p.id]; if (A) return mul(B[p.body], p.inst ? mul(A, p.inst) : A); return p.inst ? mul(B[p.body], p.inst) : B[p.body]; }          // (A: MOVE's preview)

  // ---------------- draw ----------------
  var raf = 0, PAUSED = false;          // (6 Dec, PAUSED: the phone shows another tab over the 3D view; it keeps its size and draws only for a snapshot or a pick)
  function dirty() { if (!raf) raf = requestAnimationFrame(frame); }
  function resize() {
    const dpr=Math.min(2,window.devicePixelRatio || 1);
    const w=Math.max(1,Math.round(cv.clientWidth*dpr)),h=Math.max(1,Math.round(cv.clientHeight*dpr));
    if(cv.width===w && cv.height===h)return;
    cv.width=w;cv.height=h;
    if(WS==='assembly' && AS?.op && !AS.contact && !AS.manualCamera)assemblyCamera();
    else refitScene();
  }
  // (10 Dec) 2: selected (a 40 % --sel tint and the outline), 1: only hovered (18 %, no outline), 0: neither. The same in every workspace and display mode.
  var SEL = new Set(), SEL_AMT = 0.40, HOV_AMT = 0.18, SEL_MIN = 0.26;          // (SEL_MIN: the least change a selected surface shows, 0.26 ≈ 66 of 255)
  var SEE_A = [0.22, 0.45, 0.7];          // a see-through part's opacity by hiState: faint, hovered (the pre-highlight reads, as before 10 Dec), selected
  function hiState(p, detail) { return SEL.has(p) ? 2 : !detail && (p === st.hover || !!(HOVT && HOVT[p.id])) ? 1 : 0; }
  function mixv(a, b, k) { return [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k]; }
  let depthPreview=null;
  function focused() { return depthPreview || (XR && !hidden(XR) ? XR : null); }
  function assemblyXray(){return AS && AS.op && (AS.op.mode!=='overview' || !!AS.elecFocus) && !AS.contact;}
  function xrayMode(){if(showStudyField() && studyField)return true;if(WS==='manufacturing')return printScope;return AS ? assemblyXray() : focused() || XSET || (st.disp==='xray'?XALL:null);}
  function inX(p) {
    if(showStudyField() && studyField)return p.id===activeStudy.part;
    if(WS==='manufacturing')return printParts.has(p.id) || (mfgView==='all' && SEL.has(p));          // (the printed parts solid, the rest ghosts; a selection only tints and outlines: it never turns another printed part into a ghost; (12 Dec) a bought part chosen in All components shows solid among the ghosts)
    if(AS)return AS.elecFocus ? AS.elecFocus.has(p.id) : AS.active.has(p.id) || AS.op?.preloadCarrier===p.id;
    var F=focused();return F?p===F:XSET?!!XSET[p.id]:st.disp==='xray' && selectedParts.includes(p);
  }
  function trp(p) {return AS || WS==='manufacturing' ? false : st.disp==='see' || !!TR[p.id];}
  function ghostP(p) {return p.role==='reference';}          // (10 Dec) a reference object: a ghost in every view, for fit and clearance only
  var XALL = {};
  function frame(force) {
    raf = 0; if (PAUSED && force !== true) return; resize();
    if (!parts.length && !window.BoardViewer?.ready) return;
    var flying=fly();
    if(force!==true)drawJointDetail();
    var pulsing=drawScene(cv.width,cv.height,cam,false);
    if(pendingPick){var q=pendingPick;pendingPick=null;doPick(q);}
    for(var hk=0;hk<HOOKS.length;hk++)HOOKS[hk]();
    if(pulsing && !pulseT)pulseT=setTimeout(function(){pulseT=0;dirty();},90);
    if(flying)dirty();
  }
  function drawScene(width,height,view,detail) {
    var manufacturing=WS==='manufacturing',solved=showStudyField() && !!studyField,contextual=AS || manufacturing || solved;
    var pal=PAL[theme], LN=!manufacturing && !solved && st.style==='lines', F=AS?null:focused(), X=xrayMode(), A=view.axes || camAxes(),dir=A[2],up=A[3];
    var ed=st.ortho?Math.max(view.dist*1.5,3000):view.dist,e=addv(view.target,dir,ed);
    var proj=st.ortho?ortho(view.dist*Math.tan(cam.fov/2),width/height,1,ed*2+4000):persp(cam.fov,width/height,Math.max(5,view.dist/80),view.dist*12);
    if(!detail)coverShift(proj);          // (12 Dec) a docked panel over the canvas: the view's centre is the middle of what it leaves free
    VP=mul(proj,lookAt(e,view.target,up));
    if(!detail){cameraNav.sync(worldToView(A[0]),worldToView(A[1]),worldToView(dir));cameraNav.state(st.view,st.ortho);}
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.viewport(0,0,width,height);
    gl.clearColor(pal.bg[0], pal.bg[1], pal.bg[2], 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.disable(gl.CULL_FACE);
    var U = PR.u; gl.useProgram(PR.p);
    gl.uniformMatrix4fv(U.uVP, false, VP); gl.uniform3fv(U.uEye, e); gl.uniform3fv(U.uL, viewToWorld(LIGHT)); gl.uniform3fv(U.uUp, viewToWorld([0,1,0])); gl.uniform1f(U.uQ, 1);
    SEL = new Set(selectedParts);
    gl.uniform3fv(U.uSky, pal.sky); gl.uniform3fv(U.uGround, pal.ground); gl.uniform3fv(U.uHiCol, pal.sel);
    gl.uniform4fv(U.uShadowCol, pal.shadow); gl.uniform1f(U.uShadow, 0); gl.uniform1f(U.uHi, 0); gl.uniform1f(U.uHiAmt, SEL_AMT); gl.uniform1f(U.uHiMin, 0); gl.uniform1f(U.uStress, 0);
    gl.disableVertexAttribArray(2); gl.vertexAttrib1f(2, 0);
    var CV = clipV(); gl.uniform4fv(U.uClip, [0, 0, 0, 1]); gl.uniform1f(U.uCap, SEC.on ? 1 : 0); gl.uniform3fv(U.uCapCol, pal.cap);          // (the grid is never cut)
    if (!detail && cam.pitch > 0.02 && !LN) {
      gl.uniformMatrix4fv(U.uM, false, zUp()?rotAxis([0,0,0],[1,0,0],90):ident()); gl.uniform1f(U.uUnlit, 1); gl.uniform1f(U.uAlpha, 1); gl.disableVertexAttribArray(1); gl.vertexAttrib3f(1, 0, 1, 0);
      var FG = floorGrid();
      if (WS !== 'assembly') [[FG[0], pal.minor], [FG[1], pal.major]].forEach(function (g) {          // (no floor grid in an assembly guide: the model and its shadow only)
         gl.uniform3fv(U.uColor, g[1]); gl.bindBuffer(gl.ARRAY_BUFFER, g[0].b); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 12, 0); gl.drawArrays(gl.LINES, 0, g[0].n); });
      var FA = WS !== 'assembly' && floorAxes(FG);
      if (FA) { gl.bindBuffer(gl.ARRAY_BUFFER, FA.b); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 12, 0);
        FA.axes.forEach(function (ax, k) { gl.uniform3fv(U.uColor, mixv(pal.bg, hexRGB(AXC[ax === 0 ? 0 : zUp() ? 1 : 2]), 0.75)); gl.drawArrays(gl.LINES, 2 * k, 2); }); }
      gl.uniform4fv(U.uClip, CV);
      gl.uniform1f(U.uUnlit, 0); gl.uniform1f(U.uQ, QS);                     // soft planar shadow
      gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); gl.uniform1f(U.uShadow, 1);
      gl.enable(gl.STENCIL_TEST); gl.clear(gl.STENCIL_BUFFER_BIT); gl.stencilFunc(gl.EQUAL, 0, 0xff); gl.stencilOp(gl.KEEP, gl.KEEP, gl.INCR);          // each floor pixel shaded once
      sceneParts().forEach(function (p) { if (hidden(p,detail) || p.small || ghostP(p) || (X ? !inX(p) : trp(p))) return; gl.uniformMatrix4fv(U.uM, false, partM(p,detail)); drawTris(p.g); });
      gl.disable(gl.STENCIL_TEST); gl.uniform1f(U.uShadow, 0); gl.depthMask(true); gl.disable(gl.BLEND);
    }
    gl.uniform1f(U.uQ, QS); gl.uniform1f(U.uUnlit, 0); gl.uniform1f(U.uAlpha, 1); gl.uniform4fv(U.uClip, CV);
    if (X) {                                                          // X-ray: every other part a faint ghost (in a line drawing only its edges), then the part(s) drawn over them
      var ghosts = sceneParts().filter(function (p) { return !inX(p) && !ghostP(p) && !hidden(p,detail) && (contextual || !p.small); });
      gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); gl.uniform1f(U.uUnlit, 1);
      gl.uniform3fv(U.uColor, AS?(theme==='dark'?[.55,.60,.66]:[.16,.19,.23]):contextual?(theme==='dark'?[.68,.74,.80]:[.30,.36,.41]):pal.ghost); gl.uniform1f(U.uAlpha,manufacturing ? .09 : AS ? .42 : solved ? .26 : pal.ghostA);
      if (!LN) ghosts.forEach(function (p) { gl.uniformMatrix4fv(U.uM, false, partM(p,detail)); drawTris(p.g); });
      gl.uniform3fv(U.uColor,AS?(theme==='dark'?[.82,.86,.9]:[.07,.08,.1]):contextual?(theme==='dark'?[.76,.81,.85]:[.19,.24,.28]):pal.ghostEdge); gl.uniform1f(U.uAlpha,manufacturing ? .35 : AS ? .8 : solved ? .66 : pal.ghostE);
      ghosts.forEach(function (p) { if (!p.g.eb) return; gl.uniformMatrix4fv(U.uM, false, partM(p,detail)); drawEdges(p.g); });
      var chosen = ghosts.filter(function (p) { return SEL.has(p); });          // (a selected part among the ghosts keeps the selection's colour)
      if (chosen.length) { gl.uniform3fv(U.uColor, pal.sel); gl.uniform1f(U.uAlpha, 0.4); chosen.forEach(function (p) { gl.uniformMatrix4fv(U.uM, false, partM(p,detail)); drawTris(p.g); }); }
      gl.depthMask(true); gl.disable(gl.BLEND); gl.uniform1f(U.uUnlit, 0); gl.uniform1f(U.uAlpha, 1); gl.clear(gl.DEPTH_BUFFER_BIT);
    }
    gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1.0, 1.0);
    var solid = sceneParts().filter(function (p) { return !hidden(p,detail) && !ghostP(p) && (X ? inX(p) : !trp(p)); }), mapped = {}, pa = 0.12 + 0.38 * (0.5 + 0.5 * Math.sin(performance.now() / 1000 * 4.5)), pulsing = false;
    solid.forEach(function (p) {
      gl.uniformMatrix4fv(U.uM, false, partM(p,detail));
      var hs = hiState(p, detail);
      if (LN) { if (PULSE[p.base]) pulsing = true; gl.uniform1f(U.uUnlit, 1); gl.uniform3fv(U.uColor, hs ? mixv(pal.bg, pal.sel, hs === 2 ? SEL_AMT : HOV_AMT) : pal.bg); drawTris(p.g); return; }          // a line drawing: faces in the background colour hide what is behind
      var sm = showStudyField() && p.id===activeStudy.part ? studyField : !manufacturing && (st.col === 'stress' || (p === F && XRS)) && mapOf(p);
      if (sm) { mapped[p.id] = 1; drawStress(sm); return; }
      var pu = !contextual && !hs && !!PULSE[p.base], mk = !contextual && !hs && !pu && !!MARK[p.id]; if (pu) pulsing = true;
      gl.uniform3fv(U.uColor, partColor(p)); gl.uniform1f(U.uSpec, p.spec); gl.uniform1f(U.uHi, hs || pu || mk ? 1 : 0);
      gl.uniform1f(U.uHiMin, hs === 2 ? SEL_MIN : 0);
      if (hs) { gl.uniform3fv(U.uHiCol, pal.sel); gl.uniform1f(U.uHiAmt, hs === 2 ? SEL_AMT : HOV_AMT); }
      else if (pu) { gl.uniform3fv(U.uHiCol, PULSE[p.base] === 1 ? pal.pulse : PULSE[p.base]); gl.uniform1f(U.uHiAmt, pa); } else if (mk) { gl.uniform3fv(U.uHiCol, pal.mark); gl.uniform1f(U.uHiAmt, 0.5); }
      drawTris(p.g);
    });
    gl.uniform1f(U.uUnlit, 0);
    gl.disable(gl.POLYGON_OFFSET_FILL);
    gl.uniform1f(U.uUnlit, 1); gl.uniform1f(U.uHi, 0); gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    if (st.edges || LN) {
      gl.uniform3fv(U.uColor, LN ? pal.ink : pal.edge); gl.uniform1f(U.uAlpha, LN ? 1 : pal.edgeA);
      solid.forEach(function (p) {
        if (mapped[p.id] || !p.g.eb) return;
        var c = SEL.has(p) ? pal.selEdge : LN ? (PULSE[p.base] ? (PULSE[p.base] === 1 ? pal.pulse : PULSE[p.base]) : MARK[p.id] ? pal.mark : null) : null; if (c) gl.uniform3fv(U.uColor, c);          // (the selection's edges in --sel-edge)
        gl.uniformMatrix4fv(U.uM, false, partM(p,detail)); drawEdges(p.g); if (c) gl.uniform3fv(U.uColor, LN ? pal.ink : pal.edge);
      });
    }
    gl.disable(gl.BLEND); gl.uniform1f(U.uUnlit, 0); gl.uniform1f(U.uAlpha, 1);
    // (10 Dec) transparent parts, then the reference ghosts; the selection last, so neither washes out its tint: a selected transparent part over the
    // other layers, a selected solid part drawn again at its own depth over the ghosts (an equal depth passes; whatever is in front of it still hides it)
    // (10 Dec, round 3) the hovered see-through part likewise after the other layers and the ghosts, before the selection: see-through parts blend in list
    // order with depth writes off, so the layers drawn after it washed its pre-highlight out (the kingpin bolt changed by 5 of 255 under the pointer, 70 alone)
    var see = X ? [] : sceneParts().filter(function (p) { return trp(p) && !ghostP(p) && !hidden(p,detail); }), seeSel = [], seeHov = [], seeRest = [];
    see.forEach(function (p) { var h = hiState(p); (h === 2 ? seeSel : h === 1 ? seeHov : seeRest).push(p); });
    if (seeRest.length) drawSee(seeRest, pal, LN);
    var phantoms = sceneParts().filter(function (p) { return ghostP(p) && !hidden(p,detail); });
    if (phantoms.length) {
      drawPhantoms(phantoms, pal, LN, detail);
      var lift = solid.filter(function (p) { return SEL.has(p) && !mapped[p.id]; });
      if (lift.length) {
        gl.useProgram(PR.p); gl.disable(gl.BLEND); gl.depthMask(true); gl.depthFunc(gl.LEQUAL); gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1.0, 1.0);
        gl.disableVertexAttribArray(2); gl.vertexAttrib1f(2, 0); gl.uniform1f(U.uAlpha, 1); gl.uniform1f(U.uCap, SEC.on ? 1 : 0); gl.uniform4fv(U.uClip, CV);
        gl.uniform1f(U.uUnlit, LN ? 1 : 0); gl.uniform1f(U.uHi, LN ? 0 : 1); gl.uniform3fv(U.uHiCol, pal.sel); gl.uniform1f(U.uHiAmt, SEL_AMT); gl.uniform1f(U.uHiMin, LN ? 0 : SEL_MIN);
        lift.forEach(function (p) { gl.uniformMatrix4fv(U.uM, false, partM(p,detail)); if (LN) gl.uniform3fv(U.uColor, mixv(pal.bg, pal.sel, SEL_AMT)); else { gl.uniform3fv(U.uColor, partColor(p)); gl.uniform1f(U.uSpec, p.spec); } drawTris(p.g); });
        gl.disable(gl.POLYGON_OFFSET_FILL);
        if (st.edges || LN) { gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.uniform1f(U.uUnlit, 1); gl.uniform1f(U.uHi, 0); gl.uniform3fv(U.uColor, pal.selEdge); gl.uniform1f(U.uAlpha, LN ? 1 : pal.edgeA);
          lift.forEach(function (p) { if (!p.g.eb) return; gl.uniformMatrix4fv(U.uM, false, partM(p,detail)); drawEdges(p.g); }); gl.disable(gl.BLEND); }
        gl.uniform1f(U.uHi, 0); gl.uniform1f(U.uHiMin, 0); gl.uniform1f(U.uUnlit, 0); gl.uniform1f(U.uAlpha, 1);
      }
    }
    if (seeHov.length) drawSee(seeHov, pal, LN);
    if (seeSel.length) drawSee(seeSel, pal, LN);
    if (!detail) drawOutline(width, height, pal);
    return pulsing;
  }
  // (10 Dec) the selection's outline: the selected parts drawn flat into a mask (no depth test: a part behind others is outlined too), then a full-screen pass paints
  // --sel-edge where the mask is empty but a texel within 2 px × dpr is set. Scissored to the selection's box on the screen.
  var ofb = null, otex = null, ow = 0, oh = 0, OL = null, OQ = null;
  function ensureOutline() {
    if (!OL) {
      OL = program('attribute vec3 aP; varying vec2 vUv; void main(){ vUv = aP.xy * 0.5 + 0.5; gl_Position = vec4(aP.xy, 0.0, 1.0); }',
        ['precision mediump float; varying vec2 vUv; uniform sampler2D uMask; uniform vec2 uPx; uniform float uR; uniform vec3 uCol;',
         'float m(vec2 o){ return texture2D(uMask, vUv + o).a; }',
         'void main(){ if (m(vec2(0.0)) > 0.5) discard; float hit = 0.0;',
         '  for (int i = 1; i <= 4; i++) { float r = float(i); if (r > uR + 0.01) break; vec2 d = uPx * r, e = d * 0.7071;',
         '    hit += m(vec2(d.x, 0.0)) + m(vec2(-d.x, 0.0)) + m(vec2(0.0, d.y)) + m(vec2(0.0, -d.y)) + m(e) + m(-e) + m(vec2(e.x, -e.y)) + m(vec2(-e.x, e.y)); }',
         '  if (hit < 0.5) discard; gl_FragColor = vec4(uCol, 1.0); }'].join('\n'));
      OQ = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, OQ); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 0, 1, -1, 0, -1, 1, 0, -1, 1, 0, 1, -1, 0, 1, 1, 0]), gl.STATIC_DRAW);
    }
    if (ofb && ow === cv.width && oh === cv.height) return;
    if (ofb) { gl.deleteFramebuffer(ofb); gl.deleteTexture(otex); }
    ow = cv.width; oh = cv.height;
    otex = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, otex); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, ow, oh, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    ofb = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, ofb); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, otex, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }
  function selectionBox(list, width, height) {                       // the selection's box on the screen (device pixels), null when a corner is behind the camera
    var b = bounds(list, false, true); if (!b) return null;
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (var i = 0; i < 8; i++) {
      var q = projectPoint([(i & 1 ? b.hi : b.lo)[0], (i & 2 ? b.hi : b.lo)[1], (i & 4 ? b.hi : b.lo)[2]], width, height); if (!q) return null;
      x0 = Math.min(x0, q[0]); y0 = Math.min(y0, q[1]); x1 = Math.max(x1, q[0]); y1 = Math.max(y1, q[1]);
    }
    return [x0, y0, x1, y1];
  }
  function drawOutline(width, height, pal) {
    var list = sceneParts().filter(function (p) { return SEL.has(p) && !hidden(p); });
    if (!list.length || !VP) return;
    ensureOutline();
    var dpr = Math.max(1, Math.min(2, width / Math.max(1, cv.clientWidth))), R = Math.round(2 * dpr), box = selectionBox(list, width, height);
    if (box && (box[2] < -R || box[3] < -R || box[0] > width + R || box[1] > height + R)) return;          // (all of it off the screen)
    gl.bindFramebuffer(gl.FRAMEBUFFER, ofb); gl.viewport(0, 0, ow, oh); gl.disable(gl.SCISSOR_TEST);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.disable(gl.DEPTH_TEST); gl.disable(gl.BLEND);
    gl.useProgram(PK.p); gl.uniformMatrix4fv(PK.u.uVP, false, VP); gl.uniform1f(PK.u.uShadow, 0); gl.uniform1f(PK.u.uQ, QS); gl.uniform4fv(PK.u.uClip, clipV()); gl.uniform3fv(PK.u.uPick, [1, 1, 1]);
    list.forEach(function (p) { gl.uniformMatrix4fv(PK.u.uM, false, partM(p)); drawTris(p.g); });
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, width, height);
    if (box) { var x = Math.max(0, Math.floor(box[0]) - R - 2), y = Math.max(0, Math.floor(height - box[3]) - R - 2); gl.enable(gl.SCISSOR_TEST); gl.scissor(x, y, Math.min(width, Math.ceil(box[2]) + R + 2) - x, Math.min(height, Math.ceil(height - box[1]) + R + 2) - y); }
    gl.useProgram(OL.p); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, otex);
    gl.uniform1i(OL.u.uMask, 0); gl.uniform2fv(OL.u.uPx, [1 / ow, 1 / oh]); gl.uniform1f(OL.u.uR, R); gl.uniform3fv(OL.u.uCol, pal.selEdge);
    gl.bindBuffer(gl.ARRAY_BUFFER, OQ); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 12, 0);
    gl.disableVertexAttribArray(1); gl.disableVertexAttribArray(2); gl.drawArrays(gl.TRIANGLES, 0, 6);
    gl.disable(gl.SCISSOR_TEST); gl.enable(gl.DEPTH_TEST); gl.useProgram(PR.p);
  }
  function drawPhantoms(list, pal, LN, detail) {                     // (10 Dec) reference objects: faint faces and their edges, the X-ray ghost look, over the solid parts
    var U = PR.u, sel = function (p) { return selectedParts.includes(p); };
    gl.uniform1f(U.uCap, 0); gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); gl.uniform1f(U.uUnlit, 1); gl.uniform1f(U.uHi, 0);
    if (!LN) list.forEach(function (p) { gl.uniformMatrix4fv(U.uM, false, partM(p,detail)); gl.uniform3fv(U.uColor, sel(p) ? pal.sel : pal.ghost); gl.uniform1f(U.uAlpha, sel(p) ? .3 : pal.ghostA * 1.6); drawTris(p.g); });
    gl.uniform3fv(U.uColor, pal.ghostEdge); gl.uniform1f(U.uAlpha, Math.min(1, pal.ghostE * 1.8));
    list.forEach(function (p) { if (!p.g.eb) return; gl.uniformMatrix4fv(U.uM, false, partM(p,detail)); drawEdges(p.g); });
    gl.depthMask(true); gl.disable(gl.BLEND); gl.uniform1f(U.uUnlit, 0); gl.uniform1f(U.uAlpha, 1);
  }
  function drawSee(see, pal, LN) {                                    // transparent parts (the V8 viewer's see-through look): their own colour, faint, over the solid ones; their edges (a selected one: 70 %, drawn last)
    gl.uniform1f(PR.u.uCap, 0);
    var U = PR.u;
    gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false);
    if (!LN) {
      gl.uniform1f(U.uUnlit, 0); gl.uniform1f(U.uSpec, 0.1);
      see.forEach(function (p) { var h = hiState(p); gl.uniformMatrix4fv(U.uM, false, partM(p)); gl.uniform3fv(U.uColor, partColor(p)); gl.uniform1f(U.uAlpha, SEE_A[h]); gl.uniform1f(U.uHi, h ? 1 : 0); gl.uniform1f(U.uHiAmt, h === 2 ? SEL_AMT : HOV_AMT); gl.uniform1f(U.uHiMin, h === 2 ? SEL_MIN : 0); drawTris(p.g); });
      gl.uniform1f(U.uHi, 0); gl.uniform1f(U.uHiMin, 0);
    }
    gl.uniform1f(U.uUnlit, 1); gl.uniform1f(U.uAlpha, LN ? 0.3 : 0.6);
    see.forEach(function (p) { if (!p.g.eb) return; gl.uniform3fv(U.uColor, SEL.has(p) ? pal.selEdge : LN ? pal.ink : pal.edge); gl.uniformMatrix4fv(U.uM, false, partM(p)); drawEdges(p.g); });          // (the selection's edges in --sel-edge, as in the solid pass)
    gl.depthMask(true); gl.disable(gl.BLEND); gl.uniform1f(U.uUnlit, 0); gl.uniform1f(U.uAlpha, 1);
  }
  var pulseT = 0;
  function ortho(h, aspect, n, f) { var m = new Float32Array(16); m[0] = 1 / (h * aspect); m[5] = 1 / h; m[10] = -2 / (f - n); m[14] = -(f + n) / (f - n); m[15] = 1; return m; }
  // (12 Dec) COVER: the rows of the canvas a docked panel covers (CSS px; wiring.js sets them through
  // BoardViewer.cover). The projection's centre moves to the middle of the rest (a lens shift: orbit, zoom and pan keep turning about what is framed
  // there), and every fit (a step's component, a selection, the whole board) fits the rest. Only in the Assembly workspace, where the panel docks,
  // and (13 Dec) in Manufacturing, under its COMPONENTS dock.
  // (13 Dec) In Assembly two panels lie there: the wiring dock ('dock') and the chosen part's panel under the 3D view ('part', asPart): COVER is their sum.
  var COVER = { top: 0, bottom: 0 }, COVERS = { dock: { top: 0, bottom: 0 }, part: { top: 0, bottom: 0 } };
  function coverOf() {
    var H = Math.max(1, cv.clientHeight), on = WS === 'assembly' || WS === 'manufacturing', t = on ? Math.min(COVER.top, H * .85) : 0, b = on ? Math.min(COVER.bottom, H * .85 - t) : 0;
    return { top: t, bottom: b, free: Math.max(1, H - t - b), H: H };
  }
  function coverShift(P) { var c = coverOf(), s = (c.bottom - c.top) / c.H; if (s) { if (st.ortho) P[13] += s; else P[9] -= s; } return P; }
  function setCover(c, from) {
    COVERS[from === 'part' ? 'part' : 'dock'] = { top: Math.max(0, +(c && c.top) || 0), bottom: Math.max(0, +(c && c.bottom) || 0) };
    var t = COVERS.dock.top + COVERS.part.top, b = COVERS.dock.bottom + COVERS.part.bottom;
    if (Math.abs(t - COVER.top) < .5 && Math.abs(b - COVER.bottom) < .5) return false;
    COVER = { top: t, bottom: b };
    if (WS === 'assembly' && AS && AS.op && !AS.contact && !AS.manualCamera && cv.clientWidth > 1 && cv.clientHeight > 1) assemblyCamera();          // (the step's framing, in the new free area; never while the view is hidden, as in print)
    dirty(); return true;
  }
  function freeArea() { var c = coverOf(); return { left: 0, top: c.top, width: cv.clientWidth, height: c.free }; }          // (the canvas rectangle the 3D is framed in, CSS px)
  function partMesh(id, own) {          // (12 Dec, wiring-real.js) a part's triangles where the guide seats it (mm, the guide's world frame) and its own colour; own: in its own frame (13 Dec: its side view, asPart)
    var p = byId[id]; if (!p || !p.g || !p.g.pos || !p.g.idx) return null;
    var g = p.g, q = g.q || QS, M = own ? null : p.inst || null, n = g.nv, out = new Float32Array(n * 3);
    for (var k = 0; k < n; k++) {
      var x = g.pos[3 * k] * q, y = g.pos[3 * k + 1] * q, z = g.pos[3 * k + 2] * q;
      if (M) { out[3 * k] = M[0] * x + M[4] * y + M[8] * z + M[12]; out[3 * k + 1] = M[1] * x + M[5] * y + M[9] * z + M[13]; out[3 * k + 2] = M[2] * x + M[6] * y + M[10] * z + M[14]; }
      else { out[3 * k] = x; out[3 * k + 1] = y; out[3 * k + 2] = z; }
    }
    return { pos: out, idx: g.idx, nt: g.nt, color: hexColor(componentColor(p)), name: p.name || '' };
  }
  function toScreen(w) { return projectPoint(w,cv.clientWidth,cv.clientHeight); }
  function projectPoint(w,width,height) {
    if (!VP) return null;
    var x = VP[0] * w[0] + VP[4] * w[1] + VP[8] * w[2] + VP[12], y = VP[1] * w[0] + VP[5] * w[1] + VP[9] * w[2] + VP[13], q = VP[3] * w[0] + VP[7] * w[1] + VP[11] * w[2] + VP[15];
    return q > 1e-6 ? [(x / q * 0.5 + 0.5) * width, (0.5 - y / q * 0.5) * height] : null;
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
  function drawPick() {                                              // the pick pass into the pick buffer (left bound): each part in its own colour, as a click sees the view
    ensurePick();
    var X=xrayMode(), anyT = st.disp === 'see' || Object.keys(TR).length > 0;
    gl.bindFramebuffer(gl.FRAMEBUFFER, pfb); gl.viewport(0, 0, pw, ph); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.disable(gl.BLEND); gl.enable(gl.DEPTH_TEST); gl.useProgram(PK.p); gl.uniformMatrix4fv(PK.u.uVP, false, VP); gl.uniform1f(PK.u.uShadow, 0); gl.uniform1f(PK.u.uQ, QS); gl.uniform4fv(PK.u.uClip, clipV());
    [0, 1, 2].forEach(function (pass) {                            // transparent parts first, any solid part over them, the part in X-ray over its ghosts: a click picks what you see
      if ((pass === 0 && !anyT) || (pass === 2 && !X)) return;
      if (pass) gl.clear(gl.DEPTH_BUFFER_BIT);
      sceneParts().forEach(function (p, k) {
        if ((p.pseudo && !(p.wire && AS && AS.elecFocus)) || ghostP(p) || hidden(p) || (X && inX(p) ? 2 : trp(p) ? 0 : 1) !== pass) return;          // (11 Dec: in Electronics a wire is picked too)
        var id = k + 1; gl.uniformMatrix4fv(PK.u.uM, false, partM(p)); gl.uniform3fv(PK.u.uPick, [(id & 255) / 255, ((id >> 8) & 255) / 255, ((id >> 16) & 255) / 255]); drawTris(p.g);
      });
    });
  }
  function pickPixel(x, y) { return [Math.floor(x * cv.width / cv.clientWidth), ph - 1 - Math.floor(y * ph / cv.clientHeight)]; }          // (a canvas CSS point: its pick-buffer pixel, GL rows bottom up)
  function doPick(q) {
    drawPick();
    var px = new Uint8Array(4), at = pickPixel(q.x, q.y);
    gl.readPixels(at[0], at[1], 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    var id = px[0] + (px[1] << 8) + (px[2] << 16); q.cb(id ? sceneParts()[id - 1] : null);
  }
  function requestPick(x, y, cb) { pendingPick = { x: x, y: y, cb: cb }; dirty(); }          // hover: one pick per frame
  function pickReady() {                                              // the last frame's camera at this canvas size (a panel opened since: draw one first)
    var dpr = Math.min(2, window.devicePixelRatio || 1); if (parts.length && (!VP || cv.width !== Math.max(1, Math.round(cv.clientWidth * dpr)) || cv.height !== Math.max(1, Math.round(cv.clientHeight * dpr)))) frame(true);
    return !!VP && parts.length > 0;
  }
  function pickAt(x, y) {                                             // a click: at once, from the last frame's camera
    var hit = null; if (pickReady()) doPick({ x: x, y: y, cb: function (h) { hit = h; } }); return hit;
  }
  function pickMany(points) {                                         // (10 Dec, round 2) what a click picks at each canvas point, from ONE pick pass and one read (checks and tools that sample the view)
    if (!pickReady()) return points.map(function () { return null; });
    drawPick();
    var buf = new Uint8Array(pw * ph * 4), list = sceneParts(); gl.readPixels(0, 0, pw, ph, gl.RGBA, gl.UNSIGNED_BYTE, buf);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return points.map(function (q) {
      var at = pickPixel(q[0], q[1]); if (at[0] < 0 || at[1] < 0 || at[0] >= pw || at[1] >= ph) return null;
      var i = (at[1] * pw + at[0]) * 4, id = buf[i] + (buf[i + 1] << 8) + (buf[i + 2] << 16), p = id ? list[id - 1] : null; return p ? p.id : null;
    });
  }

  // ---------------- drawing on the model: the exact point under the pointer (viewer8.js' measuring code) ----------------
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
    // Cast through the same framebuffer pixel centre as the colour-ID picker.
    const px=Math.floor(x*cv.width/cv.clientWidth)+.5,py=Math.floor(y*cv.height/cv.clientHeight)+.5;
    var IV = inv4(VP), nx = 2 * px / cv.width - 1, ny = 1 - 2 * py / cv.height;
    function un(z) { var w = IV[3] * nx + IV[7] * ny + IV[11] * z + IV[15]; return [(IV[0] * nx + IV[4] * ny + IV[8] * z + IV[12]) / w, (IV[1] * nx + IV[5] * ny + IV[9] * z + IV[13]) / w, (IV[2] * nx + IV[6] * ny + IV[10] * z + IV[14]) / w]; }
    var a = un(-1), b = un(1); return { o: a, d: nrm(sub(b, a)), length: Math.hypot(...sub(b,a)) };
  }
  // Slab intersections reject off-ray instances before walking their triangles.
  function intersectsBounds(o,d,g){
    let near=0,far=Infinity;
    for(let i=0;i<3;i++){
      if(Math.abs(d[i])<1e-12){if(o[i]<g.lo[i] || o[i]>g.hi[i])return false;continue;}
      const a=(g.lo[i]-o[i])/d[i],b=(g.hi[i]-o[i])/d[i];
      near=Math.max(near,Math.min(a,b));far=Math.min(far,Math.max(a,b));
      if(near>far)return false;
    }
    return true;
  }
  function hitPart(p, ray) {                     // first point where the ray meets this part's triangles, in the part's own frame (mm)
    var g = p.g; if (!g || !g.pos) return null;
    var M = partM(p), Mi = inv4(M); if (!Mi) return null;
    var o = xfP(Mi, ray.o), d = xfV(Mi, ray.d), P = g.pos, I = g.idx, q = QS, best = Infinity, E = 1e-5;
    if(!intersectsBounds(o,d,g))return null;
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
      if (t > 0 && t < best && !(SEC.on && clipped(xfP(M, [ox + dx * t, oy + dy * t, oz + dz * t])))) best = t;          // (a section: only what is drawn)
    }
    return best < Infinity ? [ox + dx * best, oy + dy * best, oz + dz * best] : null;
  }
  function raycast(x, y) {                                              // {id, body, local: the point in its body's frame (it follows the fold), world: as drawn now}
    var p = pickAt(x, y); if (!p) return null;
    var lp = hitPart(p, screenRay(x, y)); if (!lp) return null;
    return { id: p.id, body: p.body, point: lp, local: p.inst ? xfP(p.inst, lp) : lp, world: xfP(partM(p), lp) };
  }

  function depthHits(x,y){
    frame(true);
    const ray=screenRay(x,y),hits=[];
    for(const part of sceneParts()){
      if(hidden(part))continue;
      const point=hitPart(part,ray);
      if(!point)continue;
      const world=xfP(partM(part),point);
      const distance=dot(sub(world,ray.o),ray.d);
      if(distance<=ray.length)hits.push({part,distance});
    }
    return hits.sort((a,b)=>a.distance-b.distance).map(hit=>hit.part);
  }
  const depthMenu=document.createElement('div');
  depthMenu.className='component-pop';depthMenu.id='depth-menu';depthMenu.hidden=true;
  depthMenu.setAttribute('role','group');depthMenu.setAttribute('aria-label','Components under cursor, nearest first');
  document.body.append(depthMenu);
  let depthList=[],depthFrame=0;
  function previewDepth(p){
    if(p===depthPreview)return;depthPreview=p;dirty();
  }
  function closeDepth(restore=false){
    previewDepth(null);
    cancelAnimationFrame(depthFrame);depthFrame=0;
    if(depthMenu.hidden)return;
    depthMenu.hidden=true;depthList=[];
    if(restore)cv.focus({preventScroll:true});
  }
  function drawDepth(){
    const hide=displayable();
    depthMenu.innerHTML='<div class="depth-title">Under cursor · nearest first</div>'+depthList.map(p=>
      '<div class="depth-item" data-id="'+esc(p.id)+'"><button type="button" data-depth="select"><span>'+esc(labelOf(p))+'</span><small>'+esc(p.id)+'</small></button>'+
      (hide?'<button data-depth="hide" type="button" title="Hide '+esc(labelOf(p))+'" aria-label="Hide '+esc(labelOf(p))+'">'+icon('eye-off')+'</button>':'')+'</div>').join('');
  }
  function openDepth(pos,focus=true){
    if(!parts.length || GD)return;
    closeComponentMenu();hideTip();
    const next=depthHits(pos.x,pos.y);
    if(depthMenu.hidden || next.length!==depthList.length || next.some((p,i)=>p!==depthList[i])){
      depthList=next;drawDepth();
      if(!next.length)depthMenu.innerHTML='<div class="depth-title">No component under cursor</div>';
    }
    depthMenu.hidden=false;
    const rect=cv.getBoundingClientRect();placePopup(depthMenu,rect.left+pos.x+6,rect.top+pos.y+6);
    if(focus){depthMenu.tabIndex=-1;depthMenu.focus({preventScroll:true});}
  }
  function previewDepthRow(e){previewDepth(byId[e.target.closest('.depth-item')?.dataset.id] || null);}
  depthMenu.addEventListener('pointerover',previewDepthRow);
  depthMenu.addEventListener('pointerleave',()=>previewDepth(null));
  depthMenu.addEventListener('focusin',previewDepthRow);
  depthMenu.addEventListener('keydown',e=>popupKeys(e,depthMenu,closeDepth));
  depthMenu.addEventListener('click',e=>{
    const action=e.target.closest('button')?.dataset.depth,part=byId[e.target.closest('.depth-item')?.dataset.id];
    if(!action||!part)return;
    if(action==='select'){closeDepth(true);chooseParts([part],clickMode(e));return;}
    previewDepth(null);const before=displayState();HID[part.id]=1;
    pushDisplay(before,'Hide · '+labelOf(part));
    const index=depthList.indexOf(part);depthList.splice(index,1);
    if(depthList.length){
      drawDepth();depthMenu.querySelectorAll('[data-depth=hide]')[Math.min(index,depthList.length-1)].focus({preventScroll:true});
    }else closeDepth(true);
    paint();paintTree();hiddenHud();dirty();
  });
  document.addEventListener('pointerdown',e=>{if(!depthMenu.contains(e.target))closeDepth();});
  depthMenu.addEventListener('focusout',e=>{if(e.relatedTarget && !depthMenu.contains(e.relatedTarget))closeDepth();});
  window.addEventListener('resize',()=>closeDepth());
  window.addEventListener('blur',()=>closeDepth());
  const macDepth=UIKit.nav.isMac;          // (15 Dec: ui-kit.js)
  cv.setAttribute('aria-description','Alt-click or press and hold to choose a component through the model.');
  // (10 Dec) the canvas' modifiers: a click replaces the selection, Shift- or Cmd/Ctrl-click toggles (Ctrl-click on a Mac is a right-click);
  // a list row: Cmd/Ctrl-click toggles, Shift-click selects the range from the anchor row
  function toggleKey(e){return macDepth ? e.metaKey : e.ctrlKey;}
  function clickMode(e){return e.shiftKey || toggleKey(e) ? 'toggle' : 'replace';}
  function rowMode(e){return e.shiftKey ? 'range' : toggleKey(e) ? 'toggle' : 'replace';}

  // ---------------- orbit, pan, zoom ----------------
  var ptrs = {}, drag = null, pinch = null, lastPointer = null, holdTimer = 0;
  function rel(e) { var r = cv.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; }
  let secondaryPointer=null;
  function hoverAt(p) {                                              // the part under the pointer, its tooltip: after a move, a zoom or an orbit (never stale)
    if (!p) return;
    requestPick(p.x, p.y, function (hit) { var prev = st.hover; st.hover = hit; if (hit) showTip(hit, p); else hideTip(); if (prev !== hit) dirty(); });
  }
  function stopHold() { clearTimeout(holdTimer); holdTimer = 0; }
  cv.addEventListener('contextmenu',e=>{
    e.preventDefault();
    // Browsers dispatch this before or after pointerup. Pointerup distinguishes a click from a pan.
    if(!secondaryPointer && e.button===2)viewportMenuAt(e);
  });
  cv.addEventListener('pointerdown', function (e) {
    const secondary=UIKit.nav.secondary(e);          // (the right button, a two-finger click, Ctrl-click on a Mac: ui-kit.js)
    secondaryPointer=secondary ? e.pointerId : null;
    closeComponentMenu();
    if(!secondary && e.altKey && e.button===0){e.preventDefault();e.stopPropagation();openDepth(rel(e));return;}          // Alt-click: the components under the cursor
    if(AS)AS.manualCamera=true;
    cv.setPointerCapture(e.pointerId); ptrs[e.pointerId] = rel(e); closeDrops();
    if(secondary)TW=null;else land();
    var ids = Object.keys(ptrs);
    stopHold();
    if (ids.length === 2) { pinch = UIKit.nav.pinch(null, ptrs[ids[0]], ptrs[ids[1]]); drag = null; }
    else {
      drag = { p: rel(e), at: rel(e), moved: 0, pan: UIKit.nav.pans(e) };
      if (!secondary && e.button === 0 && TOOL !== 'measure') holdTimer = setTimeout(function () {          // a still press of 500 ms: the same list
        holdTimer = 0; if (!drag || drag.moved >= 5 || Object.keys(ptrs).length !== 1) return;
        var at = drag.at; drag.held = true; openDepth(at);
      }, 500);
    }
    hideTip();
  });
  cv.addEventListener('pointermove', function (e) {
    var p = rel(e); if (ptrs[e.pointerId]) ptrs[e.pointerId] = p;
    if (e.pointerType === 'mouse') lastPointer = p;
    var ids = Object.keys(ptrs);
    if (pinch && ids.length === 2) {
      var pz = UIKit.nav.pinch(pinch, ptrs[ids[0]], ptrs[ids[1]]);          // (two fingers: ui-kit.js)
      cam.dist = clampDist(cam.dist * pz.k); pan(pz.dx, pz.dy); pinch = pz; dirty(); return;
    }
    if (drag) {
      if (drag.held) return;
      var dx = p.x - drag.p.x, dy = p.y - drag.p.y; drag.p = p; drag.moved += Math.abs(dx) + Math.abs(dy);
      if (drag.moved >= 5) stopHold();
      if (drag.pan) pan(dx, dy); else orbit(dx, dy);
      dirty(); return;
    }
    if (e.pointerType === 'mouse') hoverAt(p);
  });
  function endPtr(e) {
    stopHold();
    var held = drag && drag.held, click = e.type==='pointerup' && drag && !held && drag.moved < 5 && Object.keys(ptrs).length === 1, moved = drag && drag.moved >= 5, p = rel(e);
    delete ptrs[e.pointerId]; if (Object.keys(ptrs).length < 2) pinch = null;
    if(e.pointerId===secondaryPointer){
      secondaryPointer=null;
      if(click)viewportMenuAt(e);
    }else if(click && TOOL==='measure')measureClick(p.x,p.y);
    else if (click) {
      var hit = pickAt(p.x, p.y);
      if (AS && AS.elecFocus) document.dispatchEvent(new CustomEvent('board-assembly-pick', { detail: { id: hit ? hit.id : null } }));          // (11 Dec: the Electronics schematic follows a pick in 3D)
      if (hit && hit.pseudo) { if (selectedParts.length && clickMode(e) === 'replace' && !e.defaultPrevented) chooseParts([], 'replace'); }          // (a wire of the guide is no component: nothing to select or inspect; 12 Dec: a part selected before it is let go, as on empty canvas)
      else if (hit) chooseParts([hit], clickMode(e));
      else if (clickMode(e) === 'replace' && !e.defaultPrevented) chooseParts([], 'replace');          // a click on empty canvas clears the selection (unless it closed a task's card: work8.js)
      if (hit && e.pointerType !== 'mouse') showTip(hit, p);
    }
    drag = null;
    if (moved && e.pointerType === 'mouse') hoverAt(p);          // (after an orbit or a pan: what is under the pointer now)
  }
  cv.addEventListener('pointerup', endPtr); cv.addEventListener('pointercancel', endPtr);
  cv.addEventListener('pointerleave', function () { lastPointer = null; if (!drag) { st.hover = null; hideTip(); dirty(); } });
  cv.addEventListener('wheel', function (e) { if(AS)AS.manualCamera=true; e.preventDefault(); closeComponentMenu(); closeDepth(); land(); cam.dist = clampDist(UIKit.nav.zoom(cam.dist, e.deltaY)); dirty(); hoverAt(lastPointer || rel(e)); }, { passive: false });          // (a zoom also closes an open menu and the list under the cursor: what they were for moved)
  cv.addEventListener('dblclick', function (e) {                    // a double click: fly to that part; on empty canvas, to everything
    if (TOOL === 'measure') return;
    var p = rel(e), hit = pickAt(p.x, p.y);
    flyTo(null, null, null, null, hit ? [hit] : null);
  });
  // (15 Dec) how the view turns, moves and zooms: ui-kit.js (UIKit.nav), the one source the printer's bed takes too
  function orbit(dx, dy) { UIKit.nav.orbit(cam, dx, dy); if (st.view) { st.view = ''; viewChanged(); } dirty(); }
  function clampDist(d) { return Math.max(60, Math.min(9000, d)); }
  function pan(dx, dy) {
    var [right,up]=camAxes(), wpp = 2 * cam.dist * Math.tan(cam.fov / 2) / Math.max(1, cv.clientHeight);
    UIKit.nav.pan(cam, dx, dy, right, up, wpp);
  }
  var tip = $('tip');
  function showTip(p, at) {
    var x = TIPX ? TIPX(p.id, p.base) : '';
    const cable=p.harness_checks?.[KIT];
    if(cable)x+='<small>'+esc(cable.status==='routed'?'Checked CAD route · '+cable.length_mm+' mm':'Provisional cable path · physical route open')+'</small>';
    tip.innerHTML = '<b>' + esc(labelOf(p)) + '</b>' + (x ? '<small>' + x + '</small>' : ''); tip.hidden = false;          // (TIPX returns escaped HTML)
    var W = cv.clientWidth, tw = tip.offsetWidth;
    tip.style.left = Math.max(8, Math.min(at.x + 14, W - tw - 8)) + 'px'; tip.style.top = Math.min(at.y + 16, cv.clientHeight - tip.offsetHeight - 8) + 'px';
  }
  function hideTip() { tip.hidden = true; if (TIPX) TIPX(null); }          // (the work dashboard's hover card goes with it)

  // ---------------- names ----------------
  var FAST = /^(shcs|fhcs|bhcsf|bhcs|washerL|washer|nyloc|fnut|hnut|hbolt|tnut|pem)/;
  var NICE = { shcs: 'Cap screw', fhcs: 'Countersunk screw', bhcs: 'Button head screw', bhcsf: 'Flanged button head screw', washer: 'Washer', washerL: 'Large washer', nyloc: 'Lock nut', fnut: 'Flange nut', hnut: 'Hex nut', hbolt: 'Hex bolt', tnut: 'Thin nut' };
  function split(name) {                                             // "Title (spec): what it does" -> [title, what it does]; colons and brackets inside brackets do not count
    var depth = 0, cut = -1, colon = -1;
    for (var i = 0; i < name.length; i++) {
      var c = name[i];
      if (c === '(') { if (depth === 0 && cut < 0) cut = i; depth++; } else if (c === ')') depth = Math.max(0, depth - 1);
      else if (c === ':' && depth === 0) { colon = i; break; }
    }
    var end = cut >= 0 && (colon < 0 || cut < colon) ? cut : colon;
    return [(end >= 0 ? name.slice(0, end) : name).trim(), colon >= 0 ? name.slice(colon + 1).trim() : ''];
  }
  function ownLabel(p) {                                             // the part's name as its data gives it: the Browser builds its families and positions from it
    if(PROJECT)return p.name || p.id;
    var m = FAST.exec(p.id);
    if (m && NICE[m[1]]) return NICE[m[1]] + ' ' + p.name.replace(/^\S+\s*/, '').replace('x', ' × ');
    if (m) return 'Pressed-in nut ' + ((/PEM (\S+)/.exec(p.name) || [0, ''])[1]);
    return split(p.name)[0] || p.id;
  }
  // (10 Dec, round 2) ONE name per occurrence: the Browser's row, the Inspector's title, the 3D tooltip, the menus and BoardViewer.label() all read labelOf.
  // OCC (makeTree): the occurrences the Browser names otherwise than their data, e.g. a master named like its family ('Wheel disc rear left inner').
  const OCC=new Map();
  function labelOf(p) {
    if(p.reviewSource)return labelOf(byId[p.reviewSource])+' · copy '+p.copyNumber;
    return OCC.get(p) || ownLabel(p);
  }

  // ---------------- the panel: where to buy it, its technical sheet, its stress ----------------
  function kv(k, v) { return v === '' || v == null ? '' : '<span>' + k + '</span><div>' + v + '</div>'; }
  function partSection(key,title,body) {
    return body ? '<details class="part-section" data-section="'+key+'"><summary>'+title+'</summary><div>'+body+'</div></details>' : '';
  }
  function tag(cls, t) { return '<span class="tag ' + cls + '">' + esc(t) + '</span>'; }
  function eur(v) { return '€' + v.toFixed(2); }
  function fmtMass(g) { return g >= 1000 ? (g / 1000).toFixed(2) + ' kg' : g >= 10 ? g.toFixed(0) + ' g' : g.toFixed(1) + ' g'; }
  function link(name, url) { return url ? '<a href="' + esc(url) + '" target="_blank" rel="noopener">' + esc(name) + '</a>' : esc(name); }
  function lineHTML(x) {                                              // PRICE IS: how the price is known, in the report's words (build8.py HOW_T)
    var s = x.shops[0] || ['', ''], pt = [x.how === 'read' ? 'ok' : 'warn', String(R.how[x.how] || x.how).toUpperCase()];
    var h = '<p class="listing">' + esc(x.what) + '</p><div class="kv">' + kv('SHOP', '<b>' + link(s[0], s[1]) + '</b>') + kv('QUANTITY', x.qty + ' for the board')
      + (x.pack > 1 ? kv('PACK', Math.ceil(x.qty / x.pack) + ' × pack of ' + x.pack) : '')
      + kv('PRICE', '<b>' + eur(x.cost) + '</b>' + (x.qty > 1 ? ' · ' + eur(x.unit) + ' each' : '')) + kv('PRICE IS', tag(pt[0], pt[1]) + (x.item === 'equivalent' ? ' ' + tag('warn', 'EQUIVALENT ITEM') : '')) + '</div>';
    if (x.pick || x.note) h += '<details><summary>HOW TO CHOOSE IT</summary>' + (x.pick ? '<p>' + esc(x.pick) + '</p>' : '') + (x.note ? '<p>' + esc(x.note) + '</p>' : '') + '</details>';
    return h;
  }
  function madeHTML(m, p) {
    var pr = m.quote === 'print', ORD = ['step', 'pdf', 'dxf', 'stl'], ext = m.files.map(function (f) { return f.slice(f.lastIndexOf('.') + 1).toLowerCase(); }).sort(function (a, b) { return ORD.indexOf(a) - ORD.indexOf(b); });
    var f0 = m.files.length ? m.files[0].split('/').pop() : '', stem = f0 ? f0.slice(0, f0.lastIndexOf('.')) : '', files = stem ? esc(stem) + ' <span class="em">' + ext.map(function (x) { return '.' + x; }).join(' ') + '</span>' : '';
    var price = m.quote === 'same' && m.usd1 != null ? ['<b>$' + m.usd1.toFixed(2) + '</b> for one board', tag('ok', 'PCBWAY AUTOMATIC PRICE, ' + R.quoteDate)]
      : m.quote === 'byhand' ? ['', tag('warn', 'NO AUTOMATIC PRICE: ASK FOR A QUOTE')] : m.quote === 'changed' ? ['', tag('warn', 'NEW QUOTE NEEDED: CHANGED SINCE ' + R.quoteDate)]
      : m.quote === 'new' ? ['', tag('warn', 'NEW PART: QUOTE NEEDED')] : ['', ''];
    return '<p class="listing">' + esc(pr ? (p.make || '3D-printed') : 'Cut' + (/bent/.test(m.proc) ? ' and bent' : '') + ' by PCBWay (sheet metal)') + '</p><div class="kv">'
      + kv('SHOP', pr ? 'PCBWay, or print it yourself' : '<b>' + link('PCBWay sheet metal', R.pcbway) + '</b>') + kv('FILES', (files ? '<b>' + files + '</b><br>' : '') + '<small>in ORDER / ' + esc(m.folder) + '</small>')
      + kv('QUANTITY', m.qty + ' for the board') + kv('PRICE', price[0]) + kv('PRICE IS', price[1]) + '</div>';
  }
  function buyHTML(p) {
    var i = R.pi[p.id] || {};
    if (KIT === 'public' && i.p !== undefined) return lineHTML(R.plines[i.p]);
    if (i.m) return madeHTML(R.made[i.m], p);
    if (i.l !== undefined) return lineHTML(R.lines[i.l]);
    if (/^pem/.test(p.id)) return '<p class="listing">Pressed in by PCBWay, in the part it sits in: that part\'s drawing says which and where.</p>';
    if (p.src === 'REUSE' || /\byours\b/i.test(p.name)) return '<p class="listing">' + (KIT === 'public' ? 'Not in the public kit\'s order list.' : 'Yours, reused: nothing to buy.') + '</p>';
    return '<p class="listing">Not in the order list.</p>';
  }
  function sizeOf(p) {                                                // along the part's own axes (build8.py), largest first
    return p.sz ? p.sz.map(function (v) { return v >= 10 ? v.toFixed(0) : v.toFixed(1); }).join(' × ') + ' mm' : '';
  }
  function techHTML(p) {
    var i = R.pi[p.id] || {}, m = i.m ? R.made[i.m] : null, what = split(p.name)[1];
    const spec=p.manufacturing || {};
    const rows=kv('Review',p.fit==='Recheck manufacturing'?esc(p.fit):'')+kv('Purpose',esc(what))+kv('Material',esc(spec.material || m?.mat || p.mat || ''))+kv('Process',esc(spec.process || m?.proc || p.make || ''))+
      kv('Finish',esc(spec.finish || ''))+kv('Tolerance',esc(spec.tolerance || ''))+
      kv('Thickness',m?.t ? m.t+' mm':'')+kv('Mass',p.mass_g ? fmtMass(p.mass_g):'')+kv('File',m ? esc(i.m):'');
    return rows ? '<div class="kv">'+rows+'</div>' : '';
  }
  function partLinks(p){
    const made=R.made[(R.pi[p.id]||{}).m],file=made?.files.find(f=>/\.pdf$/i.test(f));
    const rev=PROJECT?.revision || DATA.assembly?.projectRevision,params=new URLSearchParams({part:p.id});
    if(rev)params.set('rev',rev);
    else if(modelRevision)params.set('rev',modelRevision);
    else if(DATA.assembly?.cadSignature){params.set('design',R.design);params.set('signature',DATA.assembly.cadSignature);}
    const history=PROJECT_PATH+'history',online=/^https?:$/.test(location.protocol);
    const drawing=rev ? history+'/drawing.pdf?'+params+'&view=inline' : file?orderURL(made,file):'';          // (14 Dec: it opens in the browser, as the board's /order/ PDF; the server's view=inline)
    const makeLink=(url,label,icon)=>'<a href="'+esc(url)+'" target="_blank" rel="noopener">'+UIKit.icon(icon)+label+'</a>';          // (icon: the kit's name)
    let links=(PROJECT || file) && drawing && !ghostP(p) ? makeLink(drawing,'Drawing PDF','drawing'):'';
    // (14 Dec: a part's drawing and its files are the part's, here, as the board's; the Drawings tab is gone) its STEP, and its DXF when it is cut
    // flat: the files its Manufacturing row offers (14 Dec, the review: flatPart alone gave a bought zinc-plated screw a DXF the server does not have,
    // a 404: a bought part is never cut)
    if(PROJECT && rev && !ghostP(p) && p.drawingAvailable)for(const f of projectRow(p).files.filter(f=>f.download))
      links+='<a href="'+esc(f.href)+'" download>'+UIKit.icon('download')+f.label+'</a>';
    if(online)links+=makeLink(history+'?'+params,'History','chart');
    return links ? '<div class="part-files">'+links+'</div>' : '';
  }
  function catalogLink(label,url){
    try{return new URL(url).protocol==='https:' ? link(label,url) : '';}catch{return '';}
  }
  function publicOrderLink(source){
    if(!source || !source.label || !['part','material','fabrication'].includes(source.kind))return '';
    try{
      const url=new URL(source.url);
      if(url.protocol!=='https:' || !url.hostname.includes('.') || url.username || url.password || url.port)return '';
      return '<a class="order-source" href="'+esc(url.href)+'" target="_blank" rel="noopener noreferrer">'+esc(source.label)+'</a>';
    }catch{return '';}
  }
  function projectSourcing(p){
    const spec=p.manufacturing || {},purchase=spec.purchase || {};
    const catalog=catalogLink(purchase.mpn,purchase.catalog);
    const rows=kv('Fabricator',esc(spec.supplier || ''))+kv('Manufacturer',esc(purchase.manufacturer || ''))+
      kv('Part number',catalog || esc(purchase.mpn || ''))+kv('Geometry',esc(purchase.geometry || ''))+
      kv('Sources',[catalogLink('Drawing',purchase.drawing),catalogLink('CAD',purchase.cad)].filter(Boolean).join(' · '))+
      kv(spec.orderSource?.kind==='material'?'Buy material':spec.orderSource?.kind==='fabrication'?'Fabricator link':'Buy part',publicOrderLink(spec.orderSource));
    return rows ? '<div class="kv">'+rows+'</div>' : '';
  }
  function evidenceHTML(p) {                                           // what was read about a bought part (v10/parts/<bom>): the maker's table against what the board needs
    var e = R.evidence && R.evidence[p.bom]; if (!e) return '';
    var m = e.maker_table || {}, n = e.needs || {}, ok = m.C0_kN != null && n.C0_min_kN != null ? m.C0_kN >= n.C0_min_kN : null;
    return '<p class="listing">' + esc(e.part) + '</p><div class="kv">'
      + (m.D ? kv('MAKER', m.d + ' × ' + m.D + ' × ' + m.B + ' mm' + (m.mass_kg ? ' · ' + m.mass_kg + ' kg' : '')) : '')
      + (m.C0_kN != null ? kv('RATINGS', 'C ' + m.C_kN + ' kN · C0 <b>' + m.C0_kN + ' kN</b>' + (ok == null ? '' : ' ' + tag(ok ? 'ok' : 'bad', ok ? 'ENOUGH' : 'TOO LOW')) + (n.C0_min_kN != null ? '<br><small>needs C0 ≥ ' + n.C0_min_kN + ' kN: ' + esc(n.why) + '</small>' : '')) : '')
      + (m.inner_holes ? kv('HOLES', 'inner ' + esc(m.inner_holes) + '<br>outer ' + esc(m.outer_holes) + (n.inner_holes ? '<br><small>needs: inner ' + esc(n.inner_holes) + '; outer ' + esc(n.outer_holes) + '</small>' : '')) : '')
      + (e.arrival_checks ? kv('ON ARRIVAL', '<ol class="chk">' + e.arrival_checks.map(function (c) { return '<li>' + esc(c) + '</li>'; }).join('') + '</ol>') : '') + '</div>'
      + (e.pics || []).map(function (q) { return '<figure class="evp"><img alt="' + esc(q[0]) + '" src="' + q[1] + '" data-zoom="1"><figcaption>' + esc(q[0]) + '</figcaption></figure>'; }).join('')
      + (e.read ? '<p class="small muted">read ' + esc(e.read) + '</p>' : '');
  }
  $('pb').addEventListener('click', async function (e) {
    if(e.target.closest('[data-project-features]')){await openFeatureRail();revisionTrack.value='features';openSelectedTrack();return;}
    var im = e.target.closest('img[data-zoom]'); if (!im) return; var lb = document.createElement('div'); lb.id = 'lb'; lb.innerHTML = '<img alt="" src="' + im.src + '">'; lb.addEventListener('click', function () { lb.remove(); }); document.body.appendChild(lb); });
  var RUN_T = { front: 'FRONT HALF', rear: 'REAR HALF', plain: 'REAR HALF, PLAIN PLATES' };
  function n2(v) { return v.toFixed(2); }
  function stressHTML(p) {
    var k = stressKey(p); if (!k) return '';
    var run = R.runs[k.run];
    if (!run.ok) return '<p class="pend"><b>' + RUN_T[k.run] + ': RUN PENDING</b><small>' + esc(run.why) + '</small></p>';
    var rows = run.rows[k.name] || [];
    function row(r) {
      var g = n2(r[1]), nd = n2(r[2]); if (!r[3] && +g >= +nd) g = r[1].toFixed(3);
      return '<tr><td title="'+esc(r[4] || r[0])+'">'+esc(r[0])+'</td><td class="'+(r[3]?'hi':'lo')+'">'+g+'</td><td>'+nd+'</td></tr>';
    }
    function table(list){return '<table class="part-stress"><thead><tr><th scope="col">Case</th><th scope="col">Safety</th><th scope="col">Required</th></tr></thead><tbody>'+list.map(row).join('')+'</tbody></table>';}
    var h='<p class="small muted">'+RUN_T[k.run]+' · '+run.n+' load cases</p>'+table(rows.slice(0,4));
    if(rows.length>4)h+='<details><summary>More cases ('+(rows.length-4)+')</summary>'+table(rows.slice(4))+'</details>';
    var on = XR === p && XRS; if (mapOf(p)) h += '<button class="btn sbtn" id="sbtn" type="button" aria-pressed="' + on + '">' + (on ? 'BACK TO THE WHOLE BOARD' : 'SHOW ITS STRESS') + '</button>';
    return h;
  }
  function srcOf(p) { return p.proc === 'PRINT' ? '3D-PRINTED' : p.src === 'MAKE' ? 'MADE' : p.src === 'REUSE' ? 'YOURS' : p.src === 'PUBLIC' ? 'PUBLIC KIT' : 'BOUGHT'; }
  let inspectedId='',inspectedHTML='';
  // (10 Dec, round 2) On a desk the Inspector is a dock of its own height below the Browser, there with or without a selection ('No selection'):
  // a click on a row never changes the list's height, so no row moves under the pointer (the next click lands where it was aimed, a row's menu opens at the pointer)
  function paint() {
    const panelEl=$('panel'),body=$('pb');
    panelEl.classList.toggle('empty',!SELP);
    if(!SELP){
      if(DESK.matches && (inspectedId || $('pt').textContent!=='Inspector')){$('pt').textContent='Inspector';body.replaceChildren();inspectedId='';inspectedHTML='';}
      return;
    }
    const p=SELP,same=inspectedId===p.id;
    $('pt').textContent=selectedParts.length>1 ? selectedParts.length+' components selected' : labelOf(p);
    if(p.reviewSource || selectedParts.length>1){
      body.textContent=selectedParts.length>1 ? selectedParts.map(labelOf).join(' · ') : 'Review copy of '+p.reviewSource;
      inspectedId='';inspectedHTML='';return;
    }
    const meta=[ghostP(p)?'Reference object · fit and clearance only':PROJECT?p.policy:srcOf(p),sizeOf(p)].filter(Boolean).map(esc).join(' · ');
    const fam=(PATHS.get(p) || []).find(n=>n.kind==='family'),family=fam && fam.parts.length>1 && fam.label!==labelOf(p) ? '<p class="part-family">'+esc(fam.label)+' · ×'+fam.parts.length+'</p>' : '';          // (the family's name under the occurrence's)
    const featureButton=PROJECT&&p.policy==='parametric'?'<button type="button" class="btn" data-project-features>Features</button>':'';
    const html=family+'<p class="part-meta">'+meta+'</p>'+featureButton+(CHG[p.id]?'<p class="chgl">Changed · '+esc(CHG[p.id])+'</p>':'')+partLinks(p)+
      (ghostP(p)?'<p class="listing">The owner\'s item or a model to design around: never made, bought, drawn, quoted or installed. Collision and clearance checks use it.</p>':'')+
      partSection('spec','Specifications',techHTML(p)) + (ghostP(p)?'':partSection('buy','Sourcing',PROJECT?projectSourcing(p):buyHTML(p)))+
      (PROJECT ? partSection('fit','Assembly and clearance','<div data-fit-part="'+esc(p.id)+'"></div>') : '')+
      partSection('evidence','Supplier checks',evidenceHTML(p))+partSection('stress','Stress results',stressHTML(p));
    if(!same || html!==inspectedHTML){
      const open=same ? Array.from(body.querySelectorAll('details'),d=>d.open):[];
      const active=body.contains(document.activeElement)?document.activeElement:null;
      const focus=same && active && Array.from(body.querySelectorAll('summary,button,a')).indexOf(active);
      body.innerHTML=html;inspectedHTML=html;inspectedId=p.id;
      body.querySelectorAll('details').forEach((d,i)=>{d.open=!!open[i];});
      if(typeof focus==='number' && focus>=0)body.querySelectorAll('summary,button,a')[focus]?.focus({preventScroll:true});
      if(!same)$('panel').scrollTop=0;
    }
  }
  async function partFit(node){
    const part=node.dataset.fitPart,rev=PROJECT.revision;
    const stamp=(node.request || 0)+1;node.request=stamp;
    node.textContent='Reading checks…';
    try{
      const response=await fetch(PROJECT_PATH+'history/fit?'+new URLSearchParams({rev,part}));
      if(!response.ok)throw Error('Could not read the component checks.');
      const evidence=await response.json();
      if(node.request!==stamp || !node.isConnected || evidence.project!==PROJECT.id || evidence.part!==part || evidence.revision!==rev || PROJECT.revision!==rev)return;
      const link=(text,chapter,step)=>{
        const a=projectElement('a',text),hash=new URLSearchParams({ws:'assembly'});
        if(chapter){hash.set('chapter',chapter);hash.set('step',step);}
        a.href=PROJECT_PATH+'?rev='+rev+'#'+hash;
        a.onclick=async event=>{
          if(event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)return;
          event.preventDefault();setWs('assembly');
          if(projectGuideRequest)await projectGuideRequest;
          if(chapter && PROJECT.revision===rev && WS==='assembly' && AS)assemblyLink(chapter,step);
        };
        return a;
      };
      node.replaceChildren();
      for(const check of evidence.clearances){
        const label=check.current?(check.meetsMinimum?'Passed':'Outside requirement'):'Recheck';
        const row=projectElement('p'),value=check.overlapMm3?studyNumber(check.overlapMm3)+' mm³ interference':studyNumber(check.distanceMm)+' mm gap';
        row.append(projectElement('strong',check.name),document.createElement('br'),label+' · '+value+' · '+studyNumber(check.minimumMm)+' mm required'+(check.current?'':' · checked on an older design'));          // (12 Dec, coherence walk 7: no revision number outside the timeline)
        node.append(row);
      }
      if(evidence.steps.length){
        for(const row of evidence.steps){
          const line=projectElement('p');
          line.append(link('Step '+row.chapter+'.'+row.step+' · '+row.title,row.chapter,row.step),
                      document.createElement('br'),row.hold || 'No hold recorded for this step.');
          node.append(line);
        }
      }else if(evidence.assembly==='pending' || evidence.assembly==='unassigned'){
        node.append(link(evidence.assembly==='pending'?'Open assembly review':'Joint awaiting an assembly step'));
      }else if(!evidence.clearances.length)node.textContent='No joints or clearance checks recorded.';
    }catch(error){
      if(node.request!==stamp || !node.isConnected)return;
      const retry=projectElement('button','Retry','btn');retry.type='button';retry.onclick=()=>partFit(node);
      node.replaceChildren(error.message+' ',retry);
    }
  }
  $('pb').addEventListener('toggle',event=>{
    if(event.target.matches('details[data-section=fit][open]'))partFit(event.target.querySelector('[data-fit-part]'));
  },true);
  function refreshPartFit(){
    const node=$('pb').querySelector('details[data-section=fit][open] [data-fit-part]');
    if(node)partFit(node);
  }
  document.addEventListener('surface-check-saved',event=>{
    if(event.detail?.revision===PROJECT?.revision)refreshPartFit();
  });
  // ---------------- the selection (10 Dec, UX lane A): one ordered list, one write path ----------------
  let selectionAnchor=null;                                          // the tree row a Shift range starts from (its node key)
  function chooseParts(list,mode='replace',opts={}){                 // mode: replace | toggle | range (a caller's range of rows: the anchor stays)
    const add=[...new Set((list||[]).filter(Boolean))];
    let next=add;
    if(mode==='toggle'){
      const remove=add.length>0 && add.every(p=>selectedParts.includes(p));
      next=remove ? selectedParts.filter(p=>!add.includes(p)) : selectedParts.concat(add.filter(p=>!selectedParts.includes(p)));
    }
    if(mode!=='range')selectionAnchor=opts.anchor ?? null;
    select(next[0] || null,!!opts.fromTree,!!opts.quiet,next);
  }
  function select(p, fromTree, keep=false, members=p?[p]:[]) {
    members=[...new Set(members.filter(Boolean))];
    if(p && members[0]!==p)members=[p,...members.filter(q=>q!==p)];
    p=members[0] || null;
    if(selectedParts.length!==members.length || members.some((part,i)=>part!==selectedParts[i]))groupOffset=[0,0,0];
    selectedParts=members;
    if (p !== SELP && railOpen && SELP && railPart) {                   // (the feature timeline follows the primary part: its own focus ends)
      railPlayer.cancel();railFocused=false;railView=null;if(XR===railBody){XR=null;XRS=false;}
      rail.set(CADTimeline.features(PROJECT_ID,railPart.revision,railPart),railPart.tip);
    }
    SELP = p;
    if(railOpen && railList && p && !p.reviewSource && p.id!==railPart?.id){railFocused=false;railChoose(p.id,false);}
    railSelectionChanged();          // (10 Dec, layout: the Component track and the Analysis face loads follow the selection)
    if (DESK.matches) { $('tabpart').hidden = true; $('panel').hidden = false; }          // (a desk: the Inspector dock is always there, so a selection never opens, unfolds or resizes a panel; the phone keeps its part sheet)
    else { $('tabpart').hidden = !SELP; if (SELP && !keep) { sideTab('part'); sideOpen(true, false); } else if (!SELP && SIDE.tab === 'part') { sideTab(SIDE.back); if (!SIDE.live) sideOpen(false, false); } }
    paint(); legend(); viewChanged();
    if (SELP && !fromTree) reveal(SELP); else paintTree();          // (a row picked in the tree stays where it is: a pointer is on it, or the keys brought it into view)
    syncLists(true);
    toolUI(); dirty();
    if (window.BoardWork && BoardWork.picked) BoardWork.picked(SELP ? SELP.reviewSource || SELP.id : null);          // (the work dashboard tells the agents what the owner has selected)
  }
  function setFocus(on) {                                            // SHOW ITS STRESS: the part alone with its stress colours (its button, Esc leaves)
    var p = SELP; if (!p) return;
    on = !!on && !!mapOf(p); XR = on ? p : null; XRS = on; if (on) { XSET = null; delete HID[p.id]; flyTo(null, null, null, null, [p]); }
    paint(); legend(); hiddenHud(); paintTree(); dirty();
  }
  function setXray(on) {                                             // X-RAY (X): every other part a faint ghost, the selection solid; it stays until X, Esc or Show all and never moves the camera
    if (on && !selectedParts.length) return;
    XR = null; XRS = false; XSET = on ? Object.fromEntries(selectedParts.map(p => [p.id, 1])) : null;
    if (on) selectedParts.forEach(p => { delete HID[p.id]; });
    paint(); legend(); hiddenHud(); paintTree(); dirty();
  }
  function exitXray() { XR = null; XRS = false; XSET = null; if (st.disp === 'xray') setDisp('shaded'); paint(); legend(); hiddenHud(); paintTree(); dirty(); }
  // (10 Dec, tasks lane) a task's card (work8.js): its parts become the ONE selection, in the X-RAY display (every other part a ghost); closing the
  // card puts back the selection and the display that were there. Returns what to put back
  function taskLook(ids) {
    const was = { sel: selectedParts.map(p => p.id), disp: st.disp, xset: XSET ? Object.keys(XSET) : null, xr: XR ? XR.id : null, xrs: XRS };
    const list = Object.keys(expand(ids)).map(i => byId[i]).filter(p => p && !offVariant(p));
    if (!list.length) return was;
    was.hid = list.filter(p => HID[p.id]).map(p => p.id); list.forEach(p => { delete HID[p.id]; });          // (a part hidden by the owner shows for the card, then hides again)
    chooseParts(list, 'replace', { quiet: true }); XR = null; XRS = false; XSET = null; setDisp('xray');
    paint(); legend(); hiddenHud(); paintTree(); dirty(); return was;
  }
  function taskLookEnd(was) {
    if (!was) return;
    (was.hid || []).forEach(i => { HID[i] = 1; }); chooseParts(was.sel.map(i => byId[i]).filter(Boolean), 'replace', { quiet: true }); setDisp(was.disp);
    XSET = was.xset ? Object.fromEntries(was.xset.filter(i => byId[i]).map(i => [i, 1])) : null; XR = (was.xr && byId[was.xr]) || null; XRS = !!XR && was.xrs;
    paint(); legend(); hiddenHud(); paintTree(); dirty();
  }
  function toggleSee() { command('transparent'); }
  $('pb').addEventListener('click', function (e) { if (e.target.closest('#sbtn')) setFocus(!(XR === SELP && XRS)); });
  $('pclose').addEventListener('click', function () { chooseParts([], 'replace'); });
  // Hide, transparent, X-ray and isolate act on the parts they show (display-only workspaces: Design, Analysis, BOM, Drawings)
  function displayable() { return !AS && WS !== 'manufacturing' && !(showStudyField() && studyField); }
  function selectionNode() { return { parts: selectedParts.slice(), label: selectedParts.length > 1 ? selectedParts.length + ' components' : selectedParts[0] ? labelOf(selectedParts[0]) : '' }; }
  function command(mode) {                                           // H T X I: the whole selection, undoable; with nothing selected X and I leave their mode
    if (!displayable()) return false;
    const n = selectionNode();
    if (mode === 'isolate' && (NISO || !n.parts.length)) { if (!NISO) return false; recordDisplay('Exit isolate', () => isolate(null)); return true; }
    if (mode === 'xray' && !n.parts.length) { if (!XSET && !XR) return false; recordDisplay('Exit X-ray', exitXray); return true; }
    if (!n.parts.length) return false;
    rowAction(n, mode); return true;
  }
  function showAll() { HID = {}; TR = {}; ISO = {}; NISO = 0; XR = null; XRS = false; XSET = null; if (st.disp === 'xray' || st.disp === 'see') setDisp('shaded'); paint(); legend(); hiddenHud(); paintTree(); dirty(); }
  function hiddenHud() {                                             // one chip: ISOLATED · n · EXIT, X-RAY · EXIT or n HIDDEN · m TRANSPARENT · SHOW ALL
    var n = 0, m = 0; sceneParts().forEach(function (p) { if (offVariant(p)) return; if (HID[p.id]) n++; else if (TR[p.id]) m++; });
    var shows = displayable(), mode = !shows ? '' : NISO ? 'isolate' : XSET || XR ? 'xray' : n || m ? 'hidden' : '';
    $('hidn').hidden = !mode; $('hidn').dataset.mode = mode;
    $('hidnt').textContent = mode === 'isolate' ? 'ISOLATED · ' + NISO : mode === 'xray' ? 'X-RAY' : [n ? n + ' HIDDEN' : '', m ? m + ' TRANSPARENT' : ''].filter(Boolean).join(' · ');
    $('showall').textContent = mode === 'hidden' ? 'SHOW ALL' : 'EXIT';
    $('showall').title = mode === 'hidden' ? tipOf('showAll') : mode === 'isolate' ? tipOf('isolate', 'Exit isolate') : tipOf('xray', 'Exit X-ray');
  }
  $('showall').addEventListener('click', function () {
    var mode = $('hidn').dataset.mode;
    if (mode === 'isolate') recordDisplay('Exit isolate', () => isolate(null)); else if (mode === 'xray') recordDisplay('Exit X-ray', exitXray); else recordDisplay('Show all', showAll);
  });
  function legend() {
    if(PROJECT && WS==='analysis'){
      const show=showStudyField() && !!studyField;
      $('legend').hidden=!show;
      if(show){$('legend').querySelector('small:last-of-type').textContent=studyNumber(studyField.maxMPa);$('legt').textContent='Von Mises · MPa';}
      return;
    }
    $('legend').querySelector('small:last-of-type').textContent='1.0';
    var F = focused() && XRS, on = st.col === 'stress' || !!F;
    $('legend').hidden = !on; if (!on) return;
    var act = ['front', REAR === 'plain' ? 'plain' : 'rear'].filter(function (k) { return !(R.runs[k] && R.runs[k].ok && R.runs[k].maps); });
    var lc = WS === 'analysis' && LDS && lcase();
    $('legt').textContent = 'STRESS UTILIZATION · ' + (lc ? fieldStatus() : 'WORST CASE') + (!F && act.length ? ' · GREY: ' + act.map(function (k) { return RUN_T[k]; }).join(', ') + ', NO RUN YET' : '');
  }
  function fitSelection(list) {                                      // F: fly to the selection (nothing selected: everything)
    list = list || selectedParts; if (AS) AS.manualCamera = true;
    flyTo(null, null, null, null, list.length ? list : null);
  }
  function canRemove() { return !!PROJECT && PROJECT.revision === PROJECT.head && (WS === 'design' || (WS === 'manufacturing' && mfgView === 'all')); }          // (the latest revision, where the components are listed: 12 Dec, the BOM's Remove is All components'; 14 Dec: no Drawings)
  function removeSelection() {                                       // Del: the existing remove confirmation
    const ids = selectedParts.filter(p => !p.reviewSource && byId[p.id] === p).map(p => p.id);
    if (WS !== 'design' || !canRemove() || !ids.length) return false;          // (the key works in Design; the BOM and Drawings keep the menu's Remove)
    removeProjectComponents(ids); return true;
  }
  function escapeChain() {                                           // Esc: the topmost transient, then a tool or the section, then measures, then the selection, then X-ray, then isolate
    if ($('lb')) { $('lb').remove(); return true; }
    if (!componentMenu.hidden) { closeComponentMenu(true); return true; }
    if (!depthMenu.hidden) { closeDepth(true); return true; }
    if (!qRes.hidden || !$('open').hidden || displayToggle.getAttribute('aria-expanded') === 'true') { closeDrops(); closeDisplay(); return true; }
    if (LEDIT.on && WS === 'analysis') { loadExit(); return true; }          // (12 Dec: the force bar, as X-ray's: Esc leaves it, the moved loads stay)
    if (TOOL !== 'select') { setTool('select'); return true; }
    if (SEC.on) { recordDisplay('Section off', function () { setSection(false); }); return true; }
    if (MEAS.length) { MEAS = []; toolUI(); dirty(); return true; }
    if (selectedParts.length) { chooseParts([], 'replace'); return true; }
    if ((XSET || XR) && !AS && WS !== 'manufacturing') { recordDisplay('Exit X-ray', exitXray); return true; }
    if (NISO && displayable()) { recordDisplay('Exit isolate', () => isolate(null)); return true; }
    return false;
  }
  document.addEventListener('keydown', function (e) {
    var t = e.target && e.target.tagName;
    if (document.body.classList.contains('in-machine')) return;          // (15 Dec: on a printer's page its bed has the keys, Escape too: the hidden view's section, measures and selection stay as they were)
    if (e.key === 'Escape') {
      if (e.defaultPrevented || document.querySelector('dialog[open]')) return;
      if (t === 'INPUT' || t === 'TEXTAREA' || t === 'SELECT') { e.target.blur(); closeDrops(); return; }
      if (escapeChain()) e.preventDefault();
      return;
    }
    if (t === 'INPUT' || t === 'TEXTAREA' || t === 'SELECT' || e.target?.isContentEditable || e.metaKey || e.ctrlKey || e.altKey || !window.BoardViewer?.ready || document.querySelector('dialog[open]')) return;
    if (e.key === '?') { openShortcuts(); e.preventDefault(); return; }          // (also on a project with no parts yet: ?, S, P and the tools work there; the part commands find nothing selected)
    if (e.key === 'Delete' || e.key === 'Backspace') { if (removeSelection()) e.preventDefault(); return; }
    var k = e.key.toLowerCase(), act = SHORTCUT_KEYS[k];
    if (!act || (act === 'move' || act === 'rotate') && WS === 'manufacturing') return;
    if (act === 'fit') fitSelection();
    else if (act === 'showAll') { if (!displayable()) return; recordDisplay('Show all', showAll); }
    else if (act === 'section') recordDisplay('Section', function () { setSection(!SEC.on); });
    else if (act === 'markup') { var pen = $('pen'); if (!pen || !pen.offsetParent) return; pen.click(); }          // (the pen, where its button shows)
    else if (act === 'select' || act === 'move' || act === 'rotate' || act === 'measure') setTool(act);
    else if (!command(act)) return;
    e.preventDefault();
  });
  // ---------------- the Browser (left): every level is a node: group (part.group, '/' nests) › family (×N) › instance; one row component ----------------
  // (11 Dec) the groups are the board's sections. A fastener sits in the section of the parts it holds (the nearest part that is not a fastener);
  // the wiring and the public kit's parts fall into the section they work in (the kit switch shows one kit at a time); types are found with Find
  var GROUPS = [                                                     // the board's sections: first match wins; listed in SHOW's order
    ['Decks', function (p) { return /^(deck_|grip_|clip_|clipr_)/.test(p.id); }],
    ['Latch', function (p) { return /^(cbar|latch|lt_|cfs_|cup$)/.test(p.id); }],
    ['Hinge, grip, lock', function (p) { return /^(pin$|piv_|det|leaf|lshim|grip$|endp|strut)/.test(p.id); }],
    ['Steering head', function (p) { return /^(bar_|bsh_|bush_)/.test(p.id) || /^(car|yoke|espr)/.test(p.body); }],
    ['Fork, front wheel', function (p) { return p.body === 'steer' || p.body === 'fwheel'; }],
    ['Front rails', function (p) { return /^rail_f/.test(p.id); }],
    ['Rear frame', function (p) { return /^(rail_r|drv|dsp_|rplt|xa_|xb_)/.test(p.id); }],
    ['Motor, belt, rear wheel', function (p) { return p.body === 'rwheel' || /^(axr|motor|mpulley|belt|mpost|mplate|bguard|foam_m)/.test(p.id); }],
    ['Battery box, electronics', function () { return true; }]];
  var SHOW = [6, 7, 0, 2, 5, 1, 3, 4, 8], TREE = [], ROWS = [], OPEN = {}, HOVT = null, TREE_KEY = 'folding-board-tree';
  if(PROJECT){
    TREE_KEY='cad-tree/'+PROJECT_ID;
  }
  const OPEN_KEY='cad-tree-open/'+PROJECT_ID;                        // the expanded rows, kept per project (true: open, false: closed by hand)
  try{const saved=JSON.parse(localStorage.getItem(OPEN_KEY) || 'null');if(saved && typeof saved==='object' && !Array.isArray(saved))for(const [k,v] of Object.entries(saved))if(typeof v==='boolean')OPEN[k]=v;}catch{}
  function keepOpen(){try{localStorage.setItem(OPEN_KEY,JSON.stringify(OPEN));}catch{/* this visit only */}}
  function sectionIndex(p, host) {                                   // (11 Dec) the board section of a part; a fastener takes its host's
    var q = FAST.test(p.id) && host ? host.get(p) || p : p;
    for (var i = 0; i < GROUPS.length; i++) if (GROUPS[i][1](q)) return i;
    return GROUPS.length - 1;
  }
  function fastenerHosts() {                                        // each fastener -> the nearest part that is not a fastener or a wire (box distance from its centre)
    var all = sceneParts().filter(function (p) { return !offVariant(p); }), box = new Map(), out = new Map();
    function bb(p) { var b = box.get(p); if (b === undefined) { b = bounds([p], false, true); box.set(p, b); } return b; }
    var hosts = all.filter(function (p) { return !FAST.test(p.id) && p.bom !== 'wiring' && bb(p); });
    all.forEach(function (f) {
      if (!FAST.test(f.id)) return; var b = bb(f); if (!b) return;
      var c = [(b.lo[0] + b.hi[0]) / 2, (b.lo[1] + b.hi[1]) / 2, (b.lo[2] + b.hi[2]) / 2], best = null, bd = Infinity;
      hosts.forEach(function (h) { var hb = bb(h), d = 0; for (var k = 0; k < 3; k++) { var v = c[k] < hb.lo[k] ? hb.lo[k] - c[k] : c[k] > hb.hi[k] ? c[k] - hb.hi[k] : 0; d += v * v; } if (d < bd) { bd = d; best = h; } });
      if (best) out.set(f, best);
    });
    return out;
  }
  // (11 Dec) types, found from the search bar: 'fasteners', 'wheels'... list every part of that type, in every section
  var TYPES = [
    ['Fasteners', /^fasten/, function (p) { return FAST.test(p.id) || /\b(screw|bolt|nut|washer|rivet)\b/i.test(p.name || ''); }],
    ['Wiring', /^(wiring|wires?$|cables?$)/, function (p) { return p.bom === 'wiring' || /\b(wire|cable)\b/i.test(p.name || ''); }],
    ['Wheels', /^wheel/, function (p) { return p.body === 'fwheel' || p.body === 'rwheel' || /\bwheel\b/i.test(p.name || ''); }],
    ['Bearings', /^bearing/, function (p) { return /\bbearing/i.test(p.name || ''); }],
    ['Springs', /^spring/, function (p) { return /\bspring\b/i.test(p.name || ''); }]];
  let PATHS=new Map(),ROWIX=new Map(),treeFocus=null,QF=null;        // PATHS: part -> its nodes, top first; ROWIX: node key -> row; treeFocus: the row with the tab stop; QF: Find's parts
  function sideOf(p, family) {          // (12 Dec, coherence walk 7) a board instance by where it sits, never a coordinate: its half where the family has both, its side; alike ones numbered (instanceLabels)
    var c = p.inst ? [p.inst[12], p.inst[13], p.inst[14]] : p.cg, half = new Set(family.parts.map(function (q) { return q.body; })).size > 1 && /^(front|rear)$/.test(p.body) ? p.body : '';
    return [half, c ? (c[2] > 4 ? 'right' : c[2] < -4 ? 'left' : 'middle') : ''].filter(Boolean).join(' · ') || ownLabel(p);
  }
  function commonPrefix(names){let s=names[0] || '';for(const n of names)while(s && !n.startsWith(s))s=s.slice(0,-1);return s;}
  const POSITION_WORD=/^(left|right|front|rear|back|upper|lower|top|bottom|inner|outer|inboard|outboard|middle|centre|center|inside|outside)$/i;
  const wordsIn=s=>[...String(s).matchAll(/[\p{L}\p{N}]+/gu)].map(m=>({w:m[0],lw:m[0].toLowerCase(),at:m.index,end:m.index+m[0].length}));
  function familyLabelOf(list){                                      // familyName, or the instances' common prefix cut at ' · '; never a position some member does not have
    if(!PROJECT)return ownLabel(list[0]);
    if(list.length>1){const pre=commonPrefix(list.map(ownLabel)),cut=pre.lastIndexOf(' · ');if(cut>0)return pre.slice(0,cut).trim();}
    const name=list[0].familyName || ownLabel(list[0]);
    if(list.length<2)return name;
    // a family named after one occurrence ('Axle beam lower ply' holding two upper plies): its words before the brackets lose the positions some member's name lacks
    const sets=list.map(p=>new Set(wordsIn(ownLabel(p)).map(x=>x.lw))),b=name.search(/[([]/),head=b<0 ? name : name.slice(0,b),tail=b<0 ? '' : name.slice(b),out=[];
    for(const w of head.split(' ')){
      const core=w.replace(/[^\p{L}\p{N}]+$/u,''),rest=w.slice(core.length).trim();
      if(core && POSITION_WORD.test(core) && !sets.every(s=>s.has(core.toLowerCase()))){if(rest && out.length && !/[^\p{L}\p{N}]$/u.test(out[out.length-1]))out[out.length-1]+=rest;continue;}
      out.push(w);
    }
    const kept=out.join(' ').replace(/\s+/g,' ').trim();
    return kept && kept!==head.trim() ? (kept+' '+tail).trim() : name;
  }
  // A master occurrence named like its family has no name of its own. Its position comes from its id, read the way its siblings' ids read
  // ('wheel-disc-fl-in' is 'Wheel disc front left inner', so 'wheel-disc-rl-in' is 'Wheel disc rear left inner'), only when every sibling reads exactly that way.
  function idTokens(p){return p.id.toLowerCase().split(/[-_.\s]+/).filter(Boolean);}
  function coverTokens(T,W){                                         // each token to its own run of words (a word it begins, or one word per letter), the runs covering W exactly
    const used=W.map(()=>false),res=[];
    function go(ti){
      if(ti===T.length)return used.every(Boolean);
      const t=T[ti];
      for(let j=0;j<W.length;j++){
        if(used[j])continue;
        if((t.length>1 || W[j].lw===t) && W[j].lw.startsWith(t)){used[j]=true;res[ti]={at:j,n:1,init:false};if(go(ti+1))return true;used[j]=false;}
        if(t.length>1 && j+t.length<=W.length){
          let ok=true;for(let m=0;m<t.length;m++)if(used[j+m] || W[j+m].lw[0]!==t[m]){ok=false;break;}
          if(ok){for(let m=0;m<t.length;m++)used[j+m]=true;res[ti]={at:j,n:t.length,init:true};if(go(ti+1))return true;for(let m=0;m<t.length;m++)used[j+m]=false;}
        }
      }
      return false;
    }
    return go(0) ? res : null;
  }
  function positionLabel(p,family,labels){
    const sibs=family.parts.map((q,i)=>[q,labels[i]]).filter(([q,l])=>q!==p && l);if(!sibs.length)return null;
    const all=family.parts.map(idTokens);let c=0;while(all.every(t=>t.length>c+1 && t[c]===all[0][c]))c++;          // (the ids' common head says nothing about the position)
    const word=new Map(),init=new Map(),order=new Map();let frame=null;
    const learn=(m,k,v)=>{if(m.has(k) && m.get(k)!==v)return false;m.set(k,v);return true;};
    for(const [q,l] of sibs){
      const T=idTokens(q).slice(c),W=wordsIn(l);let fit=null,k0=0;
      for(let k=T.length;k<=W.length && !fit;k++){fit=coverTokens(T,W.slice(W.length-k));k0=W.length-k;}
      if(!fit)return null;
      const pre=l.slice(0,W[k0].at),post=l.slice(W[W.length-1].end);          // (the words around the position: the same for every sibling)
      if(frame && (frame[0].toLowerCase()!==pre.toLowerCase() || frame[1]!==post))return null;frame ||= [pre,post];
      for(let ti=0;ti<T.length;ti++){
        const f=fit[ti],run=W.slice(k0+f.at,k0+f.at+f.n);
        if(f.init){for(let m=0;m<run.length;m++)if(!learn(init,T[ti].length+':'+m+':'+T[ti][m],run[m].w))return null;}
        else if(!learn(word,T[ti],run[0].w))return null;
      }
      if(!learn(order,T.length,fit.map((f,ti)=>[f.at,ti]).sort((a,b)=>a[0]-b[0]).map(x=>x[1]).join()))return null;
    }
    const T=idTokens(p).slice(c),how=order.get(T.length);if(!how)return null;
    const same=[...word].every(([k,v])=>k===v.toLowerCase()),parts=[];
    for(const t of T){
      if(word.has(t)){parts.push(word.get(t));continue;}
      const letters=[...t].map((ch,m)=>init.get(t.length+':'+m+':'+ch));
      if(t.length>1 && letters.every(Boolean)){parts.push(letters.join(' '));continue;}
      if(POSITION_WORD.test(t) && same){parts.push(t);continue;}          // (a plain position word, where the siblings' ids spell theirs out too)
      return null;
    }
    const out=(frame[0]+how.split(',').map(i=>parts[+i]).join(' ')+frame[1]).trim();
    return sibs.some(([,l])=>l.toLowerCase()===out.toLowerCase()) ? null : out;
  }
  function instanceLabels(family){                                   // its own name minus the family's; a master named like its family: its position (positionLabel), else 'Name · n'; the board: the side, indexed when two collide
    const rel=[];                                                    // (rel: the row reads the own name minus the family's, under the family's row)
    const labels=family.parts.map((p,i)=>{
      if(!PROJECT){rel[i]=true;return sideOf(p,family);}
      const own=ownLabel(p),cut=own.startsWith(family.label);
      const rest=cut ? own.slice(family.label.length).replace(/^[\s·,:;\-–—]+/,'').trim() : own;
      rel[i]=cut && !!rest;
      return /^\([^()]*\)$/.test(rest) ? rest.slice(1,-1).trim() : rest;          // ('(rear)' reads 'rear')
    });
    if(PROJECT)family.parts.forEach((p,i)=>{if(!labels[i])labels[i]=positionLabel(p,family,labels) || (split(family.label)[0] || family.label)+' · '+(i+1);});          // (never a bare ':n'; ' · n', as a name ending in '2' would read '2:1' as a ratio)
    const seen={};labels.forEach(l=>{seen[l]=(seen[l]||0)+1;});
    const at={},rows=labels.map(l=>seen[l]>1 ? l+' · '+(at[l]=(at[l]||0)+1) : l);
    // each occurrence's own label: a row that is a whole name is that name; a row read under its family is the part's own name (with the row's index when two collide)
    const occ=family.parts.map((p,i)=>!PROJECT ? ownLabel(p) : rel[i] ? ownLabel(p)+rows[i].slice(labels[i].length) : rows[i]);
    return {rows,occ};
  }
  function makeTree() {
    const visible=parts.filter(p=>!offVariant(p));
    let tops=[];
    if(PROJECT){
      const root={kids:[],named:new Map()};
      for(const p of visible){
        let node=root,path='';
        for(const name of String(p.group || 'Components').split('/').map(s=>s.trim()).filter(Boolean)){
          path+=(path?'/':'')+name;
          let child=node.named.get(name);
          if(!child){child={key:'g:'+path,label:name,kind:'group',parts:[],members:[],kids:[],named:new Map()};node.named.set(name,child);node.kids.push(child);}
          child.parts.push(p);node=child;
        }
        (node===root ? (root.loose ||= []) : node.members).push(p);
      }
      tops=root.kids;
      if(root.loose)tops.push({key:'g:Components',label:'Components',kind:'group',parts:root.loose,members:root.loose,kids:[],named:new Map()});
    }else{
      const by=GROUPS.map(()=>[]),host=fastenerHosts();
      visible.forEach(p=>{by[sectionIndex(p,host)].push(p);});
      tops=SHOW.filter(i=>by[i].length).map(i=>({key:'g:'+GROUPS[i][0],label:GROUPS[i][0],kind:'group',parts:by[i],members:by[i],kids:[]}));
    }
    PATHS=new Map();OCC.clear();
    function fill(g,level,parent,trail){
      g.level=level;g.parent=parent;const path=trail.concat(g);
      const families=new Map();
      for(const p of g.members){
        const raw=PROJECT ? p.familyName || ownLabel(p) : ownLabel(p),k=raw+'|'+(p.bom || '');
        if(!families.has(k))families.set(k,{key:'f:'+g.key.slice(2)+'|'+k,kind:'family',parts:[]});
        families.get(k).parts.push(p);
      }
      const list=[...families.values()];
      for(const f of list){
        f.label=familyLabelOf(f.parts);f.level=level+1;f.parent=g;f.kids=[];
        if(f.parts.length>1){
          const names=instanceLabels(f);
          f.kids=f.parts.map((p,i)=>({key:'p:'+p.id,label:names.rows[i],kind:'part',parts:[p],level:level+2,parent:f,kids:[]}));
          f.kids.forEach(n=>PATHS.set(n.parts[0],path.concat(f,n)));
          f.parts.forEach((p,i)=>{if(names.occ[i]!==ownLabel(p))OCC.set(p,names.occ[i]);});
        }else{
          PATHS.set(f.parts[0],path.concat(f));
          if(PROJECT && f.label!==ownLabel(f.parts[0]))OCC.set(f.parts[0],f.label);          // (a family of one: its row is the occurrence's row)
        }
      }
      list.sort((a,b)=>a.label.localeCompare(b.label,'en',{numeric:true}));
      const subs=g.kids.filter(n=>n.kind==='group');
      subs.forEach(s=>fill(s,level+1,g,path));
      g.kids=subs.concat(list);g.kinds=list;g.path=path.map(n=>n.label).join(' / ');delete g.named;
    }
    tops.forEach(g=>fill(g,1,null,[]));
    const copies=reviewCopies.filter(p=>!offVariant(p));
    if(copies.length){
      const g={key:'g:review-copies',label:'Review copies',kind:'group',parts:copies,level:1,parent:null,kids:[]};
      g.kids=copies.map(p=>({key:'p:'+p.id,label:labelOf(p),kind:'part',parts:[p],level:2,parent:g,kids:[]}));
      g.kids.forEach(n=>PATHS.set(n.parts[0],[g,n]));g.defaultOpen=true;tops.push(g);
    }
    const mains=tops.filter(g=>g.key!=='g:review-copies' && !g.parts.every(ghostP));
    if(mains.length===1)mains[0].defaultOpen=true;                 // a single top-level group starts open (a 'Reference objects' group aside)
    TREE=tops;
    if(QTEXT){QF=matchParts(QTEXT).matched;filterSig='';}            // (a new revision or variant: Find's matches are these parts)
    $('tcount').textContent = visible.length;
  }
  function isOpen(n){
    if(!n.kids || !n.kids.length)return false;
    if(QF && (n.kind==='group' || n.kids.some(k=>!k.parts.some(p=>QF.has(p)))))return true;          // Find: the groups open, a family open when only some of it matches
    return Object.hasOwn(OPEN,n.key) ? OPEN[n.key] : !!n.defaultOpen;
  }
  function setOpen(n,open,keepFocus=true){
    if(!n.kids || !n.kids.length || isOpen(n)===open)return;
    OPEN[n.key]=open;keepOpen();
    const top=$('tl').scrollTop;buildTree(keepFocus);$('tl').scrollTop=top;
  }
  function allNodes(){const out=[];(function walk(list){for(const n of list){out.push(n);walk(n.kids || []);}})(TREE);return out;}
  function treeGroups(){return allNodes().filter(n=>n.kind==='group' && n.kinds && n.kinds.length && n.key!=='g:review-copies');}          // (the BOM: one table per group that holds families)
  function expandAll(){                                              // the header icon: everything open, or (all open already) everything closed
    const nodes=allNodes().filter(n=>n.kids && n.kids.length),open=!nodes.every(n=>isOpen(n));
    for(const n of nodes)OPEN[n.key]=open;keepOpen();buildTree();syncExpandAll();
  }
  function syncExpandAll(){
    const b=$('texp');if(!b)return;const nodes=allNodes().filter(n=>n.kids && n.kids.length),all=nodes.length>0 && nodes.every(n=>isOpen(n));
    b.hidden=WS!=='design' || !nodes.length;b.setAttribute('aria-pressed',String(all));
    b.title=b.ariaLabel=all?'Collapse all':'Expand all';
  }
  const componentMenu=document.createElement('div');
  componentMenu.id='component-menu';componentMenu.className='component-pop';componentMenu.hidden=true;
  componentMenu.setAttribute('role','menu');componentMenu.setAttribute('aria-label','Component options');
  document.body.append(componentMenu);
  let menuRow=null,menuAnchor=null,menuMark=null,menuMarkTop=null;          // (menuMarkTop: where the marked row sat when the menu opened on it)
  function icon(mode){return UIKit.icon(mode);}          // (the component menu's and the tree's icons: the kit's, ui-kit.js)
  // (10 Dec) one map of commands and keys: the key handler, the menu's hints, the tooltips and the ? sheet all read it
  const SHORTCUTS={fit:['F','Fit'],hide:['H','Hide'],transparent:['T','Transparent'],xray:['X','X-ray'],isolate:['I','Isolate'],showAll:['A','Show all'],section:['S','Section'],
    select:['V','Select'],move:['G','Move'],rotate:['R','Rotate'],measure:['M','Measure'],markup:['P','Markup'],remove:['Del','Remove'],clear:['Esc','Clear selection'],
    undo:[macDepth?'⌘Z':'Ctrl+Z','Undo'],redo:[macDepth?'⇧⌘Z':'Ctrl+Shift+Z, Ctrl+Y','Redo'],help:['?','Shortcuts']};          // (10 Dec, round 3: Ctrl+Y redoes too off a Mac, in Markup and the timeline)
  const SHORTCUT_KEYS={f:'fit',h:'hide',t:'transparent',x:'xray',i:'isolate',a:'showAll',s:'section',v:'select',g:'move',r:'rotate',m:'measure',p:'markup'};
  function tipOf(cmd,name){const s=SHORTCUTS[cmd];return (name || (s ? s[1] : cmd))+(s ? ' · '+s[0] : '');}
  function inspectFitPair(params){                                   // a fit pair's link (Analysis): both selected, in X-ray, framed
    if(!PROJECT || WS!=='design')return;
    const a=byId[params.get('fitFirst')],b=byId[params.get('fitSecond')];
    if(!a || !b || a===b)return;
    chooseParts([a,b],'replace');XR=null;XRS=false;XSET={[a.id]:1,[b.id]:1};delete HID[a.id];delete HID[b.id];
    flyTo(null,null,null,null,[a,b]);paint();paintTree();hiddenHud();dirty();
  }
  function modeActive(list,mode){
    if(!list.length)return false;
    if(mode==='hide')return list.every(p=>!!HID[p.id]);
    if(mode==='transparent')return list.every(p=>!!TR[p.id]);
    if(mode==='isolate')return NISO>0;
    return !!XSET && Object.keys(XSET).length===list.length && list.every(p=>!!XSET[p.id]);
  }
  function rowAction(n,mode){
    const verb=mode==='hide'&&modeActive(n.parts,'hide')?'Show':mode==='isolate'&&NISO?'Exit isolate':({hide:'Hide',transparent:'Transparent',isolate:'Isolate',xray:'X-ray'})[mode]||mode;
    return recordDisplay(verb+(n.label?' · '+n.label:''),()=>rowActionNow(n,mode));
  }
  function rowActionNow(n,mode){
    const list=n.parts;
    if(mode==='xray'){
      if(modeActive(list,'xray'))XSET=null;
      else{XR=null;XRS=false;XSET=Object.fromEntries(list.map(p=>[p.id,1]));for(const p of list)delete HID[p.id];if(st.disp==='xray')setDisp('shaded');}
    }else if(mode==='isolate'){
      const active=NISO>0;
      XR=null;XSET=null;XRS=false;
      if(st.disp==='xray')setDisp('shaded');
      if(!active)list.forEach(p=>delete HID[p.id]);
      isolate(active?null:list.map(p=>p.id));
    }else{
      const flags=mode==='hide'?HID:TR, clear=list.every(p=>!!flags[p.id]);
      for(const p of list){if(clear)delete flags[p.id];else flags[p.id]=1;}
      if(!clear){
        // Release the affected solids from an X-ray when their display changes.
        if(XR && list.includes(XR)){XR=null;XRS=false;}
        if(XSET){
          for(const p of list)delete XSET[p.id];
          if(!Object.keys(XSET).length)XSET=null;
        }
        if(mode==='transparent' && st.disp==='xray')setDisp('shaded');
      }
    }
    paint();paintTree();hiddenHud();legend();dirty();
  }
  function placePopup(el,x,y){                                       // a corner at the pointer: below and right of it, flipped above or to the left where it does not fit (a menu near the bottom opens upward)
    const w=el.offsetWidth,h=el.offsetHeight;
    el.style.left=(x+w<=innerWidth-5 ? x : x-w>=4 ? x-w : Math.max(4,innerWidth-w-5))+'px';
    el.style.top=(y+h<=innerHeight-5 ? y : y-h>=4 ? y-h : Math.max(4,innerHeight-h-5))+'px';
  }
  function closeComponentMenu(restore=false){
    if(menuMark){menuMark.classList.remove('menu-target');menuMark=null;}
    if(!menuAnchor){componentMenu.hidden=true;return;}
    if(menuAnchor.hasAttribute('aria-haspopup'))menuAnchor.setAttribute('aria-expanded','false');          // (only a menu button or the canvas reports the menu; a tree row's aria-expanded is its own)
    if(restore && menuAnchor.isConnected)menuAnchor.focus({preventScroll:true});
    componentMenu.hidden=true;menuAnchor=null;menuRow=null;menuMarkTop=null;
  }
  function refreshMenuColors(){
    const swatch=componentMenu.querySelector('.component-swatch'),reset=componentMenu.querySelector('.reset-component-color');
    if(!menuRow || !swatch)return;
    swatch.style.backgroundColor=hexColor(componentColor(menuRow.parts[0]));
    if(reset)reset.disabled=!menuRow.parts.some(p=>overrideOf(p));
  }
  const MENU_ICON={fit:1,xray:1,transparent:1,isolate:1,hide:1};          // (11 Dec: the menu keeps its icons; a mode that is on shows its icon lit, not a tick)
  function menuItem(cmd,name,{checked=null,key=null,disabled=false,cls='',lead=''}={}){
    const role=checked===null?'menuitem':'menuitemcheckbox',hint=key===null ? SHORTCUTS[cmd]?.[0] : key;
    const mark=lead || (MENU_ICON[cmd] ? icon(cmd) : checked===null ? '' : icon('check'));
    return '<button type="button" role="'+role+'" data-cmd="'+cmd+'"'+(checked===null?'':' aria-checked="'+checked+'"')+(disabled?' disabled aria-disabled="true"':'')+
      (cls?' class="'+cls+'"':'')+' title="'+esc(name+(hint?' · '+hint:''))+'"><span class="mi-lead">'+mark+'</span><span class="mi-name">'+esc(name)+'</span>'+(hint?'<kbd>'+esc(hint)+'</kbd>':'')+'</button>';
  }
  // ONE menu for tree rows, list rows (BOM, Drawings, Manufacturing), parts on the canvas and empty canvas
  function openContextMenu(target,x,y){
    closeDepth();closeComponentMenu();hideTip();
    const list=target.parts || [],shows=displayable(),h=[];
    menuRow={parts:list,label:target.kind==='empty' ? 'View' : target.label || (list.length>1 ? list.length+' components' : list[0] ? labelOf(list[0]) : '')};
    const chatOK=target.kind!=='empty' && window.BoardWork && BoardWork.attachParts;          // (11 Dec) the chat: an icon at the menu's top right
    h.push('<div class="menu-head"><span class="menu-label" aria-hidden="true">'+esc(menuRow.label)+'</span>'+(chatOK?'<button type="button" role="menuitem" class="menu-chat" data-cmd="chat" title="Chat about '+esc(menuRow.label)+'" aria-label="Chat about '+esc(menuRow.label)+'">'+UIKit.icon('chat')+'</button>':'')+'</div>');
    if(target.kind==='empty'){
      h.push(menuItem('fit','Fit all'),menuItem('home','Home',{key:''}),menuItem('showAll','Show all',{disabled:!shows}));
      if(NISO && shows)h.push(menuItem('exitIsolate','Exit isolate',{key:''}));
      h.push(menuItem('section','Section',{checked:SEC.on}),menuItem('ortho','Orthographic',{checked:!!st.ortho,key:''}));
    }else{
      h.push(menuItem('fit','Fit'));
      // (11 Dec: no 'Find in tree': a click in 3D already selects the part in the tree)
      const hidden=modeActive(list,'hide');
      h.push(menuItem('xray','X-ray',{checked:modeActive(list,'xray'),disabled:!shows}),menuItem('transparent','Transparent',{checked:modeActive(list,'transparent'),disabled:!shows}),
        menuItem('isolate',NISO?'Exit isolate':'Isolate',{checked:NISO>0,disabled:!shows}),menuItem('hide',hidden?'Show':'Hide',{checked:hidden,disabled:!shows}),
        '<div role="separator"></div>',menuItem('colour','Colour…',{key:'',cls:'choose-component-color',lead:'<i class="component-swatch"></i>'}),
        menuItem('natural','Natural colour',{key:'',cls:'reset-component-color',lead:icon('natural')}));
      if(canRemove() && list.some(p=>!p.reviewSource))
        h.push('<div role="separator"></div>',menuItem('remove',list.length>1?'Remove '+list.length+' components…':'Remove…',{cls:'remove-project-components',key:WS==='design'?null:''}));          // (Del works in Design only)
    }
    componentMenu.innerHTML=h.join('');componentMenu.setAttribute('aria-label',(target.kind==='empty'?'View options':'Options for '+menuRow.label));
    menuAnchor=target.anchor || cv;if(menuAnchor.hasAttribute('aria-haspopup'))menuAnchor.setAttribute('aria-expanded','true');
    if(target.row){menuMark=target.row;menuMark.classList.add('menu-target');menuMarkTop=menuMark.getBoundingClientRect().top;}
    refreshMenuColors();
    componentMenu.hidden=false;placePopup(componentMenu,x,y);
    componentMenu.querySelector('button[data-cmd]:not(.menu-chat):not(:disabled)')?.focus({preventScroll:true});
  }
  function menuCommand(cmd,button){
    const n=menuRow;if(!n)return;
    const list=n.parts;
    if(cmd==='colour'){
      // Capture the targets before the native picker takes focus away from the menu.
      const picker=document.createElement('input');picker.type='color';picker.value=hexColor(componentColor(list[0]));
      picker.className='component-color-picker';picker.setAttribute('aria-label','Component colour');
      const box=button.getBoundingClientRect();picker.style.left=box.left+'px';picker.style.top=box.bottom+'px';
      document.querySelectorAll('.component-color-picker').forEach(el=>el.remove());
      document.body.append(picker);const before=displayState(),label='Colour · '+n.label;
      picker.addEventListener('input',()=>setComponentColors(list,picker.value));
      picker.addEventListener('change',()=>{setComponentColors(list,picker.value);pushDisplay(before,label);picker.remove();},{once:true});
      picker.addEventListener('cancel',()=>picker.remove(),{once:true});
      closeComponentMenu(true);picker.click();return;
    }
    closeComponentMenu(cmd!=='remove' && cmd!=='findInTree');
    if(cmd==='chat'){if(window.BoardWork && BoardWork.attachParts)BoardWork.attachParts(list.map(p=>p.id),n.label,list[0] && typeof groupPath==='function' ? groupPath(list[0]) : '',seenView());return;}
    if(cmd==='fit')fitSelection(list);
    else if(cmd==='findInTree'){const p=list[0];if(p){if($('tree').classList.contains('folded'))setTree(true,true);reveal(p);const el=rowOf(p);if(el)focusRow(+el.dataset.r);}}
    else if(cmd==='xray' || cmd==='transparent' || cmd==='isolate' || cmd==='hide')rowAction(n,cmd);
    else if(cmd==='natural')recordDisplay('Natural colour · '+n.label,()=>setComponentColors(list,null));
    else if(cmd==='remove')removeProjectComponents(list.filter(p=>!p.reviewSource).map(p=>p.id));
    else if(cmd==='home')$('vhome').click();
    else if(cmd==='showAll')recordDisplay('Show all',showAll);
    else if(cmd==='exitIsolate')recordDisplay('Exit isolate',()=>isolate(null));
    else if(cmd==='section')recordDisplay('Section',()=>setSection(!SEC.on));
    else if(cmd==='ortho')setOrtho(!st.ortho);
  }
  function partMenu(list,x,y,extra={}){                              // a part or a row: it becomes the selection unless it is already in it; then THE menu
    if(!list.length)return;
    if(!list.every(p=>selectedParts.includes(p)))chooseParts(list,'replace',{fromTree:extra.from==='tree',anchor:extra.anchorKey});
    openContextMenu({kind:'part',parts:selectedParts.slice(),...extra},x,y);
  }
  function viewportMenuAt(e){
    const pos=rel(e),hit=pickAt(pos.x,pos.y);
    if(!hit){openContextMenu({kind:'empty',anchor:cv,from:'canvas'},e.clientX,e.clientY);return;}
    partMenu([hit],e.clientX,e.clientY,{anchor:cv,from:'canvas'});
  }
  cv.setAttribute('aria-haspopup','menu');
  cv.addEventListener('keydown',e=>{
    if(!(e.key==='ContextMenu' || (e.shiftKey && e.key==='F10')))return;
    e.preventDefault();const rect=cv.getBoundingClientRect();
    if(!SELP){openContextMenu({kind:'empty',anchor:cv,from:'canvas'},rect.left+rect.width/2,rect.top+rect.height/2);return;}
    const at=anchorOf(SELP.id),pos=(at && toScreen(at)) || [rect.width/2,rect.height/2];
    openContextMenu({kind:'part',parts:selectedParts.slice(),anchor:cv,from:'canvas'},rect.left+pos[0],rect.top+pos[1]);
  });
  componentMenu.addEventListener('contextmenu',e=>e.preventDefault());
  function rowMenu(row,x,y){                                         // (the row becomes the selection unless it is in it; it stays where it was, the menu opens on it)
    const n=ROWS[+row.dataset.r];if(!n)return;
    treeFocus=n.key;const y0=row.getBoundingClientRect().top;
    if(!n.parts.every(p=>selectedParts.includes(p)))chooseParts(n.parts,'replace',{fromTree:true,anchor:n.key});
    const el=row.isConnected ? row : $('tl').children[ROWIX.get(n.key)];if(!el)return;
    const dy=keepRowPut(el,y0);
    openContextMenu({kind:'part',parts:selectedParts.slice(),anchor:el,row:el,from:'tree',label:n.parts.length>1 ? n.label : ''},x,y+dy);          // (the same point of the row, after the reflow; a group's or family's own name)
  }
  $('tl').addEventListener('contextmenu',e=>{
    const row=e.target.closest('.tr');if(!row)return;
    e.preventDefault();rowMenu(row,e.clientX,e.clientY);
  });
  componentMenu.addEventListener('click',e=>{
    const b=e.target.closest('button[data-cmd]');if(!b || b.disabled)return;
    menuCommand(b.dataset.cmd,b);
  });
  function popupKeys(e,menu,close){
    const buttons=[...menu.querySelectorAll('button:not(:disabled)')],i=buttons.indexOf(document.activeElement);
    if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close(true);return;}
    if(e.key==='Tab'){close(false);return;}
    let j=-1;
    if(e.key==='ArrowDown'||e.key==='ArrowUp')j=(i+buttons.length+(e.key==='ArrowDown'?1:-1))%buttons.length;
    else if(e.key==='Home')j=0;else if(e.key==='End')j=buttons.length-1;
    if(j>=0){e.preventDefault();e.stopPropagation();buttons[j]?.focus();}
  }
  componentMenu.addEventListener('keydown',e=>{
    const k=e.key.length===1 ? e.key.toLowerCase() : e.key;
    if(!e.metaKey && !e.ctrlKey && !e.altKey && (SHORTCUT_KEYS[k] || k==='?' || k==='Delete' || k==='Backspace')){closeComponentMenu(true);return;}          // a shortcut closes the menu, then acts as usual (never behind a stale menu)
    popupKeys(e,componentMenu,closeComponentMenu);
  });
  componentMenu.addEventListener('focusout',e=>{if(e.relatedTarget && !componentMenu.contains(e.relatedTarget))closeComponentMenu();});
  $('tl').addEventListener('scroll',()=>{          // the list scrolled its marked row away from the menu: close it (not for the scroll that kept the row in place as the menu opened)
    if(!menuAnchor || !$('tl').contains(menuAnchor))return;
    if(!menuMark || !menuMark.isConnected || menuMarkTop==null || Math.abs(menuMark.getBoundingClientRect().top-menuMarkTop)>2)closeComponentMenu();
  });
  window.addEventListener('resize',()=>closeComponentMenu());
  function setMobileTree(open){
    document.body.classList.toggle('components-open',open);
    $('mobile-tree').setAttribute('aria-expanded',String(open));
    if(open)setTree(true,false);
  }
  $('mobile-tree').onclick=()=>setMobileTree(!document.body.classList.contains('components-open'));
  document.addEventListener('pointerdown',e=>{
    if(!e.target.closest('#component-menu'))closeComponentMenu();
    if(!e.target.closest('#tree,#mobile-tree,#component-menu'))setMobileTree(false);
  });
  // the visible rows, top to bottom (Find: only the matches and their ancestors, opened)
  function visibleRows(){
    const out=[];
    (function walk(list){for(const n of list){if(QF && !n.parts.some(p=>QF.has(p)))continue;out.push(n);if(isOpen(n))walk(n.kids);}})(TREE);
    return out;
  }
  const CHEVRON=UIKit.icon('next');
  function rowHTML(n,i){
    const kids=!!(n.kids && n.kids.length),open=kids && isOpen(n),c=n.parts.length,cls=n.kind==='group'?'tg':n.kind==='family'?'tk':'ti';          // (ti: an instance row; .tp is turns.css' progress card)
    return '<div class="tr '+cls+'" role="treeitem" id="tr-'+i+'" data-r="'+i+'" data-key="'+esc(n.key)+'"'+(c===1?' data-part="'+esc(n.parts[0].id)+'"':'')+' aria-level="'+n.level+'"'+(kids?' aria-expanded="'+open+'"':'')+' aria-selected="false" tabindex="-1" style="--lvl:'+(n.level-1)+'">'+
      (kids?'<button type="button" class="tt" data-do="open" tabindex="-1" aria-label="'+(open?'Collapse':'Expand')+'" title="'+(open?'Collapse':'Expand')+'">'+CHEVRON+'</button>':'<span class="tt" aria-hidden="true"></span>')+
      '<span class="tn" data-do="sel" title="'+esc(n.label)+'">'+esc(n.label)+'</span>'+
      (c && n.parts.every(ghostP) ? '<small class="role-tag" title="Reference object: fit and clearance only">REFERENCE</small>' : '')+(c>1 ? '<small class="count">'+c+'</small>' : '')+
      '<button type="button" class="row-tool eye" data-do="hide" tabindex="-1" aria-pressed="false" aria-label="Hide '+esc(n.label)+'" title="'+esc(tipOf('hide'))+'">'+icon('eye')+'</button></div>';
  }
  function buildTree(keepFocus=true) {
    closeComponentMenu();
    const had=keepFocus && $('tl').contains(document.activeElement);
    ROWS=visibleRows();ROWIX=new Map(ROWS.map((n,i)=>[n.key,i]));
    $('tl').innerHTML=ROWS.map(rowHTML).join('');
    paintTree();syncExpandAll();
    rovingStop(had);
  }
  function rovingStop(focus){                                        // one tab stop: the focused row, else the first selected row, else the first row
    let i=treeFocus!=null && ROWIX.has(treeFocus) ? ROWIX.get(treeFocus) : -1;
    if(i<0){const el=$('tl').querySelector('.tr.is-selected,.tr.is-partial');i=el ? +el.dataset.r : 0;}
    const rows=$('tl').children;
    for(const el of rows)el.tabIndex=-1;
    const el=rows[i];if(!el)return;
    el.tabIndex=0;if(focus)el.focus({preventScroll:true});
  }
  function focusRow(i){
    const el=$('tl').children[i];if(!el)return;
    treeFocus=ROWS[i].key;
    for(const r of $('tl').children)r.tabIndex=-1;
    el.tabIndex=0;el.focus({preventScroll:true});el.scrollIntoView({block:'nearest'});
  }
  function paintTree() {
    const sel=new Set(selectedParts),rows=$('tl').children;
    for(let i=0;i<rows.length;i++){
      const el=rows[i],n=ROWS[+el.dataset.r];if(!n)continue;
      const count=n.parts.length;let k=0,hid=0,iso=0,see=0;
      for(const p of n.parts){if(sel.has(p))k++;if(HID[p.id])hid++;else if(TR[p.id])see++;if(NISO && !ISO[p.id])iso++;}
      const all=count>0 && k===count;
      el.classList.toggle('is-selected',all);el.classList.toggle('is-partial',k>0 && !all);el.setAttribute('aria-selected',String(all));
      el.classList.toggle('off',count>0 && hid===count);el.classList.toggle('iso-off',count>0 && iso===count);el.classList.toggle('see',count>0 && see===count);
      const eye=el.querySelector('[data-do=hide]'),state=!hid ? 'eye' : hid===count ? 'eye-off' : 'eye-mixed',label=(hid===count?'Show ':'Hide ')+n.label;
      if(eye.dataset.state!==state){eye.dataset.state=state;eye.innerHTML=UIKit.icon(state);}
      eye.setAttribute('aria-pressed',!hid ? 'false' : hid===count ? 'true' : 'mixed');eye.setAttribute('aria-label',label);eye.title=tipOf('hide',hid===count?'Show':'Hide');
    }
  }
  function rowOf(p){                                                 // the row that shows this part: its instance row, else the deepest open node holding it
    const path=PATHS.get(p) || [];
    for(let i=path.length-1;i>=0;i--)if(ROWIX.has(path[i].key))return $('tl').children[ROWIX.get(path[i].key)];
    return null;
  }
  function scrollRowIntoView(el,center){
    const box=$('tl');if(!el || $('tree').classList.contains('folded') || !box.clientHeight)return;
    const top=el.offsetTop,bottom=top+el.offsetHeight;
    if(top>=box.scrollTop && bottom<=box.scrollTop+box.clientHeight)return;
    box.scrollTop=center ? Math.max(0,top-box.clientHeight/2+el.offsetHeight/2) : top<box.scrollTop ? top : bottom-box.clientHeight;
  }
  function reveal(p) {                                               // a part picked outside the tree: open its group chain and family, mark its row, bring it to the middle
    const path=(PATHS.get(p) || []).slice(0,-1);let opened=false;
    for(const n of path)if(n.kids && n.kids.length && !isOpen(n)){OPEN[n.key]=true;opened=true;}
    if(opened){keepOpen();buildTree();}else paintTree();          // (a rebuild only when a node opens)
    const el=rowOf(p);
    if(el){treeFocus=ROWS[+el.dataset.r].key;rovingStop(false);scrollRowIntoView(el,true);}
  }
  function rowsBetween(fromKey,toKey){
    const a=ROWIX.get(fromKey),b=ROWIX.get(toKey);
    if(a==null || b==null)return b==null ? [] : [ROWS[b]];
    return ROWS.slice(Math.min(a,b),Math.max(a,b)+1);
  }
  function keepRowPut(el,y0){                                        // after a selection change: the row back where it was (y0), where the list can scroll; returns how far it moved
    if(!el || !el.isConnected || y0==null)return 0;
    const dy=el.getBoundingClientRect().top-y0;if(Math.abs(dy)>.5)$('tl').scrollTop+=dy;
    return el.getBoundingClientRect().top-y0;
  }
  function rowChoose(n,e){                                           // click: select its parts; Cmd/Ctrl toggles; Shift: the range from the anchor row, in visible order
    const mode=rowMode(e);treeFocus=n.key;
    const el=$('tl').children[ROWIX.get(n.key)],y0=el ? el.getBoundingClientRect().top : null;
    if(mode==='range' && selectionAnchor && ROWIX.has(selectionAnchor))chooseParts(rowsBetween(selectionAnchor,n.key).flatMap(r=>r.parts),'range',{fromTree:true});
    else chooseParts(n.parts,mode==='range'?'replace':mode,{fromTree:true,anchor:n.key});
    rovingStop(false);
    keepRowPut(el,y0);          // (the Inspector dock keeps the list's height, and a tree pick scrolls nothing: the clicked row stays under the pointer, even one cut by the list's edge)
  }
  $('tl').addEventListener('click', function (e) {
    var r = e.target.closest('.tr'); if (!r) return;
    var n = ROWS[+r.getAttribute('data-r')], b = e.target.closest('[data-do]'), d = b ? b.getAttribute('data-do') : 'sel';
    if (!n) return;
    if (d === 'open') { treeFocus = n.key; setOpen(n, !isOpen(n), false); return; }
    if (d === 'hide') { if (displayable()) rowAction(n, 'hide'); return; }
    if (e.detail > 1) return;                                        // (the second click of a double click)
    rowClick = { key: n.key, x: e.clientX, y: e.clientY, t: e.timeStamp };
    rowChoose(n, e);
  });
  // A double click on a row fits its parts and leaves the expansion as it is. It acts on the row where it began, even when the Inspector
  // appearing above the list moved that row away from the pointer; the second click never presses what moved under it.
  var rowClick = null;
  function rowDouble(e) { return rowClick && e.timeStamp - rowClick.t < 800 && Math.abs(e.clientX - rowClick.x) < 8 && Math.abs(e.clientY - rowClick.y) < 8; }
  document.addEventListener('click', function (e) {
    if (e.detail < 2 || !rowDouble(e) || $('tl').contains(e.target)) return;
    e.preventDefault(); e.stopPropagation();
  }, true);
  document.addEventListener('dblclick', function (e) {
    if (!rowDouble(e)) return;
    var i = ROWIX.get(rowClick.key); rowClick = null; if (i == null) return;
    e.preventDefault(); e.stopPropagation(); fitSelection(ROWS[i].parts);
  }, true);
  $('tl').addEventListener('keydown', function (e) {                // the tree pattern: one tab stop, arrows move and select
    const r=e.target.closest('.tr');if(!r || e.target!==r)return;
    const i=+r.dataset.r,n=ROWS[i];if(!n)return;
    const k=e.key;
    if(k==='ContextMenu' || (e.shiftKey && k==='F10')){e.preventDefault();const b=r.getBoundingClientRect();rowMenu(r,b.left+24,b.bottom);return;}
    if(e.altKey)return;
    if(k==='ArrowDown' || k==='ArrowUp' || k==='Home' || k==='End'){
      e.preventDefault();
      const j=k==='Home' ? 0 : k==='End' ? ROWS.length-1 : Math.max(0,Math.min(ROWS.length-1,i+(k==='ArrowDown'?1:-1))),m=ROWS[j];
      focusRow(j);
      if(toggleKey(e))return;                                        // Cmd/Ctrl: focus only
      if(e.shiftKey){if(!selectionAnchor || !ROWIX.has(selectionAnchor))selectionAnchor=n.key;chooseParts(rowsBetween(selectionAnchor,m.key).flatMap(x=>x.parts),'range',{fromTree:true});}
      else chooseParts(m.parts,'replace',{fromTree:true,anchor:m.key});
      return;
    }
    if(e.metaKey || e.ctrlKey)return;
    if(k===' '){e.preventDefault();treeFocus=n.key;chooseParts(n.parts,'toggle',{fromTree:true,anchor:n.key});return;}
    if(k==='ArrowRight'){e.preventDefault();if(n.kids && n.kids.length){if(!isOpen(n)){treeFocus=n.key;setOpen(n,true);}else focusRow(i+1);}return;}
    if(k==='ArrowLeft'){e.preventDefault();if(n.kids && n.kids.length && isOpen(n)){treeFocus=n.key;setOpen(n,false);}else if(n.parent && ROWIX.has(n.parent.key))focusRow(ROWIX.get(n.parent.key));return;}
    if(k==='Enter'){e.preventDefault();fitSelection(n.parts);}
  });
  $('tl').addEventListener('focusin', function (e) { const r = e.target.closest('.tr'); if (r && ROWS[+r.dataset.r]) treeFocus = ROWS[+r.dataset.r].key; });
  $('tl').addEventListener('mouseover', function (e) { var r = e.target.closest('.tr'), h = null; if (r && ROWS[+r.getAttribute('data-r')]) { h = {}; ROWS[+r.getAttribute('data-r')].parts.forEach(function (p) { h[p.id] = 1; }); } HOVT = h; dirty(); });
  $('tl').addEventListener('mouseleave', function () { HOVT = null; dirty(); });
  function setTree(open, keep) {
    $('tree').classList.toggle('folded', !open); $('tfold').setAttribute('aria-expanded', open ? 'true' : 'false'); $('tfold').title = open ? 'Fold the list' : 'Open the list';
    if (keep) { try { localStorage.setItem(TREE_KEY, open ? 'open' : 'folded'); } catch (e) { /* storage blocked: this visit only */ } }
    refitScene();
    dirty();
  }
  $('tfold').addEventListener('click', function (e) { e.stopPropagation(); setTree($('tree').classList.contains('folded'), true); });
  $('tree').addEventListener('click', function () { if ($('tree').classList.contains('folded')) setTree(true, true); });
  (function () { var o = true; try { o = localStorage.getItem(TREE_KEY) !== 'folded'; } catch (e) { /* no storage: open */ } if (HASH.tree === '0' || HASH.tree === '1') o = HASH.tree === '1'; setTree(o, false); })();
  (function () {                                                    // the tree's roles, the expand-all icon in the header
    const tl=$('tl');tl.setAttribute('role','tree');tl.setAttribute('aria-multiselectable','true');tl.setAttribute('aria-label','Components');
    const b=document.createElement('button');b.type='button';b.className='ib';b.id='texp';b.hidden=true;
    b.innerHTML=UIKit.icon('expand');
    b.addEventListener('click',e=>{e.stopPropagation();expandAll();});
    $('tfold').before(b);
  })();
  // the list rows outside the tree (BOM, Drawings, Manufacturing): the same row model
  function membersOf(row){try{return JSON.parse(row.dataset.members).map(id=>byId[id]).filter(Boolean);}catch{return [];}}
  function listKey(row){return 'list:'+(row.dataset.key || row.dataset.bp || row.dataset.part || '');}
  function listRows(scope){return [...scope.querySelectorAll('[data-members]')].filter(r=>!r.hidden && !r.closest('[hidden]'));}
  function listChoose(row,e,scope){
    const key=listKey(row),mode=rowMode(e);
    if(mode==='range' && selectionAnchor && selectionAnchor.startsWith('list:')){
      const rows=listRows(scope),a=rows.findIndex(r=>listKey(r)===selectionAnchor),b=rows.indexOf(row);
      if(a>=0 && b>=0){chooseParts(rows.slice(Math.min(a,b),Math.max(a,b)+1).flatMap(membersOf),'range');return;}
    }
    chooseParts(membersOf(row),mode==='range'?'replace':mode,{anchor:key});
  }
  function listMenu(row,x,y){partMenu(membersOf(row),x,y,{anchor:row,row,from:'list',anchorKey:listKey(row)});}
  function syncLists(scroll){                                        // Manufacturing's and Assembly's rows follow the selection: all its parts .is-selected, some .is-partial
    const ids=new Set(selectedParts.map(p=>p.reviewSource || p.id));
    for(const scope of [$('print-parts'),$('as-extra')]){          // (14 Dec: no Drawings table)
      if(!scope)continue;let first=null;
      for(const row of scope.querySelectorAll('[data-members]')){
        let m=[];try{m=JSON.parse(row.dataset.members);}catch{}
        const k=m.filter(id=>ids.has(id)).length,all=k>0 && k===m.length;
        row.classList.toggle('is-selected',all);row.classList.toggle('is-partial',k>0 && !all);
        if(row.tagName==='BUTTON')row.setAttribute('aria-pressed',String(all));
        else if(k)row.setAttribute('aria-current','true');else row.removeAttribute('aria-current');
        const box=row.closest('tr')?.querySelector('input.mfg-check');if(box){box.checked=all;box.indeterminate=k>0 && !all;}          // (14 Dec: its checkbox)
        if(k && !first)first=row;
      }
      if(scroll && first && !scope.closest('[hidden]'))first.scrollIntoView({block:'nearest',inline:'nearest'});
      const allBox=scope.querySelector('input.mfg-check-all'),boxes=[...scope.querySelectorAll('tbody input.mfg-check')];
      if(allBox){const on=boxes.filter(b=>b.checked).length;allBox.checked=on>0 && on===boxes.length;allBox.indeterminate=on>0 && on<boxes.length;}
    }
    asPart();
  }
  // (13 Dec) The row a click in the chapter's parts list chose: its part seen from the side (its own triangles: BoardWiringReal.side) and its name, in a
  // small panel at the bottom of the 3D view, which frames in what is left, as with the wiring dock. It closes when that row is no longer chosen (Esc,
  // another choice, another chapter).
  var asPartKey=null,asPartShown='';
  function asPart(){
    const box=$('as-part');if(!box || WS!=='assembly' || !AS)return;
    const row=asPartKey?[...$('as-extra').querySelectorAll('li[data-members]')].find(r=>listKey(r)===asPartKey):null;
    const on=!!row && (row.classList.contains('is-selected') || row.classList.contains('is-partial'));
    if(!on){asPartKey=null;asPartShown='';}
    else{
      const id=JSON.parse(row.dataset.members)[0],shown=asPartKey+'|'+document.documentElement.getAttribute('data-theme');
      if(asPartShown!==shown){          // (drawn once per part and theme)
        asPartShown=shown;
        const pic=window.BoardWiringReal?.side?.(id,240,80),img=box.querySelector('img'),name=row.dataset.name || (byId[id] ? labelOf(byId[id]) : '');          // (px: the panel's room, review8.html #as-part)
        img.hidden=!pic;if(pic)img.src=pic.url;else img.removeAttribute('src');
        img.alt=pic?'Side view of '+name:'';
        box.querySelector('figcaption').textContent=name;
      }
    }
    box.hidden=!on;document.body.classList.toggle('as-part-on',on);
    setCover({top:0,bottom:on?box.offsetHeight:0},'part');
  }
  new MutationObserver(()=>{if(asPartKey){asPartShown='';asPart();}}).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});          // (its outline in the page's ink)

  // ---------------- Find (the header): a combobox over the parts; while it has text the Browser, the BOM and Drawings show only the matches ----------------
  var qEl = $('q'), qRes = $('qres'), HITS = [], hitAt = -1, QTEXT = '', filterSig = '';
  qEl.setAttribute('role','combobox');qEl.setAttribute('aria-expanded','false');qEl.setAttribute('aria-controls','qres');qEl.setAttribute('aria-autocomplete','list');
  qRes.setAttribute('role','listbox');qRes.setAttribute('aria-label','Matching components');
  function findQuery(){return qEl.value.trim().toLowerCase();}
  function groupPath(p){const path=PATHS.get(p) || [];return path.filter(n=>n.kind==='group').map(n=>n.label).join(' / ');}
  function matchParts(q){                                            // the families that match, ranked: whole word, then prefix, then substring (in the name), then elsewhere
    const hits=[],matched=new Set(),groups={},word=new RegExp('(^|[^a-z0-9])'+q.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+'($|[^a-z0-9])');
    for(const p of sceneParts()){
      if(offVariant(p))continue;
      const l=labelOf(p),f=PATHS.get(p)?.find(n=>n.kind==='family')?.label || l,ll=l.toLowerCase(),hay=(l+' '+f+' '+p.name+' '+p.id+' '+(p.file || '')+' '+p.bom).toLowerCase();
      if(hay.indexOf(q)<0)continue;
      matched.add(p);
      const fl=f.toLowerCase(),rank=word.test(fl) || word.test(ll) ? 0 : fl.indexOf(q)===0 || ll.indexOf(q)===0 ? 1 : fl.indexOf(q)>0 || ll.indexOf(q)>0 ? 2 : 3;
      if(!groups[f]){groups[f]={l:f,ps:[],top:rank,path:groupPath(p)};hits.push(groups[f]);}
      groups[f].top=Math.min(groups[f].top,rank);groups[f].ps.push(p);
    }
    hits.sort((a,b)=>a.top-b.top || a.l.localeCompare(b.l,'en',{numeric:true}));
    for(const [name,rx,is] of TYPES.slice().reverse()){                // a type first: every part of it, in every section
      if(!rx.test(q))continue;
      const ps=sceneParts().filter(p=>!offVariant(p) && is(p));if(!ps.length)continue;
      ps.forEach(p=>matched.add(p));hits.unshift({l:'Type · '+name,ps,top:-1,path:'every section'});
    }
    return {hits,matched};
  }
  function find() {
    var q = findQuery(), m = q ? matchParts(q) : { hits: [], matched: null }; HITS = m.hits; hitAt = -1;
    const matched = m.matched;
    const shown = HITS.slice(0, 8), total = HITS.reduce((n, h) => n + h.ps.length, 0);
    qRes.innerHTML = shown.map(function (h, i) { return '<div role="option" id="qo-' + i + '" data-i="' + i + '" aria-selected="false"><span>' + esc(h.l) + '</span><small>' + (h.ps.length > 1 ? h.ps.length + ' × ' : '') + esc(h.path || srcOf(h.ps[0])) + '</small></div>'; }).join('')
      + (HITS.length > 1 ? '<div role="option" id="qo-all" data-i="all" aria-selected="false" class="all"><span>All ' + HITS.length + ' matches</span><small>' + total + ' components</small></div>' : '')
      || (q ? '<div role="option" aria-disabled="true" class="none"><small>No component</small></div>' : '');
    qRes.hidden = !q; qEl.setAttribute('aria-expanded', String(!!q)); qEl.removeAttribute('aria-activedescendant');
    applyFilter(q ? matched : null, q);
  }
  function applyFilter(set, q) {                                     // the Browser and Manufacturing's components show only the matches (14 Dec: no Drawings table)
    const sig = q + '|' + (set ? [...set].map(p => p.id).join(',') : '');
    QTEXT = q; QF = set; if (sig === filterSig) return; filterSig = sig;
    buildTree(false); filterLists();
  }
  function filterLists(){mfgFind();}
  function optionCount(){return qRes.querySelectorAll('[role=option][data-i]').length;}
  function markOption(){
    const opts=[...qRes.querySelectorAll('[role=option][data-i]')];
    opts.forEach((o,i)=>{o.setAttribute('aria-selected',String(i===hitAt));o.classList.toggle('on',i===hitAt);});
    if(hitAt>=0 && opts[hitAt]){qEl.setAttribute('aria-activedescendant',opts[hitAt].id);opts[hitAt].scrollIntoView({block:'nearest'});}else qEl.removeAttribute('aria-activedescendant');
  }
  function pickHit(i,mode='replace') {                              // an option, or every match ('all')
    const list = i === 'all' ? HITS.flatMap(h => h.ps) : HITS[i] ? HITS[i].ps : [];
    if (!list.length) return;
    closeDrops(); qEl.blur(); chooseParts(list, mode);
  }
  qEl.addEventListener('input', find);
  qEl.addEventListener('focus', function () { if (qEl.value) find(); });
  qEl.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); if (qEl.value) { qEl.value = ''; find(); } else { closeDrops(); qEl.blur(); } return; }
    if (e.key === 'Enter') { e.preventDefault(); const opt = qRes.querySelectorAll('[role=option][data-i]')[hitAt]; pickHit(opt ? (opt.dataset.i === 'all' ? 'all' : +opt.dataset.i) : 'all', e.shiftKey || toggleKey(e) ? 'toggle' : 'replace'); }
    else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { const n = optionCount(); if (!n) return; hitAt = hitAt < 0 ? (e.key === 'ArrowDown' ? 0 : n - 1) : (hitAt + n + (e.key === 'ArrowDown' ? 1 : -1)) % n; markOption(); e.preventDefault(); }
  });
  qRes.addEventListener('click', function (e) { var b = e.target.closest('[role=option][data-i]'); if (b) pickHit(b.dataset.i === 'all' ? 'all' : +b.dataset.i, e.shiftKey || toggleKey(e) ? 'toggle' : 'replace'); });
  function closeDrops() { qRes.hidden = true; qEl.setAttribute('aria-expanded', 'false'); qEl.removeAttribute('aria-activedescendant'); $('open').hidden = true; }
  document.addEventListener('pointerdown', function (e) { if (!e.target.closest('.find, #status, #open')) closeDrops(); });
  // ---------------- status: the gates of build8.py in one line, what is open under it ----------------
  var S = R.status, sEl = $('status');
  if (sEl) {                                                          // (6 Dec: no pill in the top bar; SETTINGS shows the build's state)
    sEl.textContent = S.text; sEl.className = 'chip ' + (S.ok ? 'ok' : 'bad') + (S.open.length ? ' more' : '');
    $('open').innerHTML = S.open.length ? '<h3>What is open</h3><ul>' + S.open.map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ul>' : '';
    sEl.title = S.text;
    sEl.addEventListener('click', function () { if (S.open.length) { var o = $('open'); qRes.hidden = true; o.style.left = sEl.offsetLeft + 'px'; o.hidden = !o.hidden; } });
  }
  if (!S.plain) { var pb_ = document.querySelector('#rear [data-v="plain"]'); pb_.classList.add('warn'); pb_.title = 'Not cleared'; }

  // ---------------- camera fit; preset views for scripts (the bay pictures) and the view cube ----------------
  var fittedScene=null;
  function refitScene(){
    const last=fittedScene;
    const canRefit=WS==='design' || WS==='manufacturing' || (PROJECT && WS==='analysis');
    if(!last || !canRefit || TW || cv.clientWidth<=1 || cv.clientHeight<=1)return;
    const inset=railOpen?$('feature-dock').offsetHeight:0;
    if(last.width===cv.clientWidth && last.height===cv.clientHeight && last.inset===inset)return;
    if(Math.abs(cam.yaw-last.yaw)<1e-6 && Math.abs(cam.pitch-last.pitch)<1e-6 &&
       Math.abs(cam.dist-last.dist)<.01 && cam.target.every((v,i)=>Math.abs(v-last.target[i])<.01))fitView();
  }
  function bounds(list,detail,includeSmall=false) {
    var use = list ? (includeSmall ? list : list.filter(p=>!p.small)) : sceneParts().filter(p=>!hidden(p));
    if(list && !use.length)use=list;
    var lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
    use.forEach(function (p) {
      var M = partM(p,detail), g = p.g;
      for (var i = 0; i < 8; i++) {
        var c = [(i & 1 ? g.hi : g.lo)[0], (i & 2 ? g.hi : g.lo)[1], (i & 4 ? g.hi : g.lo)[2]];
        var q = [M[0] * c[0] + M[4] * c[1] + M[8] * c[2] + M[12], M[1] * c[0] + M[5] * c[1] + M[9] * c[2] + M[13], M[2] * c[0] + M[6] * c[1] + M[10] * c[2] + M[14]];
        for (var d = 0; d < 3; d++) { lo[d] = Math.min(lo[d], q[d]); hi[d] = Math.max(hi[d], q[d]); }
      }
    });
    return use.length ? { lo: lo, hi: hi } : null;
  }
  function camAxes(yaw=cam.yaw,pitch=cam.pitch) {                                               // the camera's right, up, towards-the-eye and up-hint vectors (board frame), as frame() draws
    return UIKit.nav.axes(yaw, pitch, viewToWorld);          // (15 Dec: ui-kit.js, the printer's bed's camera too)
  }
  function fitView(list, least, extraPoints) {
    var b = bounds(Array.isArray(list) ? list : null); if (!b) return;
    (extraPoints||[]).forEach(function(point){for(var i=0;i<3;i++){b.lo[i]=Math.min(b.lo[i],point[i]);b.hi[i]=Math.max(b.hi[i],point[i]);}});
    var dg = Math.hypot(b.hi[0] - b.lo[0], b.hi[1] - b.lo[1], b.hi[2] - b.lo[2]);
    if (least && Array.isArray(list) && dg < least) { var k0 = least / Math.max(1, dg), c0 = [0, 1, 2].map(function (d) { return (b.lo[d] + b.hi[d]) / 2; });          // (small parts: the board around them in sight)
      b = { lo: c0.map(function (c, d) { return c - Math.max(1, (b.hi[d] - b.lo[d]) / 2) * k0; }), hi: c0.map(function (c, d) { return c + Math.max(1, (b.hi[d] - b.lo[d]) / 2) * k0; }) }; }
    cam.target = [(b.lo[0] + b.hi[0]) / 2, (b.lo[1] + b.hi[1]) / 2, (b.lo[2] + b.hi[2]) / 2];
    fittedScene=null;
    if(!Array.isArray(list)){
      // Fit the near corners as well as the far ones. A perspective fit based on
      // the diagonal can crop the front wheel when the workspace becomes narrow.
      const axes=camAxes(),width=Math.max(1,cv.clientWidth),height=Math.max(1,cv.clientHeight);
      const vertical=Math.tan(cam.fov/2)*coverOf().free/height,horizontal=Math.tan(cam.fov/2)*width/height;          // (12 Dec: the rows a docked panel leaves free)
      const railHeight=railOpen?$('feature-dock').offsetHeight:0;
      const inset=Math.min(.35,Math.max(28,railHeight+8)/height),usableY=1-2*inset;
      let distance=0;
      for(let i=0;i<8;i++){
        const c=b.lo.map((value,k)=>((i & (1<<k)) ? b.hi[k] : value)-cam.target[k]);
        const depth=st.ortho?0:dot(c,axes[2]);
        distance=Math.max(distance,depth+Math.max(Math.abs(dot(c,axes[0]))/(.91*horizontal),Math.abs(dot(c,axes[1]))/(usableY*vertical)));
      }
      cam.dist=clampDist(distance);fittedScene=Object.assign(camNow(),{width,height,inset:railHeight});dirty();return;
    }
    if (st.ortho) {                                                   // a drawing's view: the box as seen from there fits the window, with a margin
      var A = camAxes(), w = 0, h = 0, CF = coverOf(), asp = cv.clientWidth / CF.free;          // (12 Dec: fitted in the rows a docked panel leaves free)
      for (var i = 0; i < 8; i++) { var c = [(i & 1 ? b.hi : b.lo)[0] - cam.target[0], (i & 2 ? b.hi : b.lo)[1] - cam.target[1], (i & 4 ? b.hi : b.lo)[2] - cam.target[2]]; w = Math.max(w, Math.abs(dot(c, A[0]))); h = Math.max(h, Math.abs(dot(c, A[1]))); }
      cam.dist = clampDist(Math.max(h, w / Math.max(0.2, asp)) * 1.12 * (Array.isArray(list) ? 1.6 : 1) / Math.tan(cam.fov / 2) * CF.H / CF.free); dirty(); return;
    }
    var CV2 = coverOf(), fovV = 2 * Math.atan(Math.tan(cam.fov / 2) * CV2.free / CV2.H);          // (12 Dec: the vertical angle of the rows a docked panel leaves free)
    var r = 0.5 * Math.hypot(b.hi[0] - b.lo[0], b.hi[1] - b.lo[1], b.hi[2] - b.lo[2]), aspect = Math.max(0.5, cv.clientWidth / CV2.free);
    var ex = [b.hi[0] - b.lo[0], b.hi[1] - b.lo[1], b.hi[2] - b.lo[2]], k = ex[1] > 0.6 * Math.max(ex[0], ex[2]) ? 1.05 : 0.8;   // tall (folded): fit the whole sphere
    var fit = Math.min(fovV, 2 * Math.atan(Math.tan(fovV / 2) * aspect)); cam.dist = clampDist(r / Math.sin(fit / 2) * k * (Array.isArray(list) ? 1.6 : 1)); dirty();
  }
  var VIEWS = { iso: [36, 22], side: [90, 3], top: [90, 89], front: [0, 6], rear: [180, 8], under: [30, -40], bay: [64, 58], nose: [-24, 12] };
  var STRIP = { fl: [-45, 30], fr: [45, 30], bl: [-135, 30], br: [135, 30] };          // (three-quarter views of the old strip: saved views may name them)
  function setView(v) {
    var c = CUBE[v] || STRIP[v];
    if (c) { TW = null; st.view = v;          /* (11 Dec: orthographic only when the owner turns it on) */ cam.yaw = c[0] * D; cam.pitch = c[1] * D; fitView(); viewChanged(); return; }          // a drawing's views: orthographic
    if (v === 'persp') v = 'iso';
    var p = VIEWS[v]; if (!p) return; st.ortho = false; st.view = ''; cam.yaw = p[0] * D; cam.pitch = p[1] * D; viewChanged();
    if (v === 'bay') { parts.filter(isDeck).forEach(function (q) { HID[q.id] = 1; }); hiddenHud(); cam.target = [325, 105, 0]; cam.dist = 760; dirty(); return; }
    if (v === 'nose') { cam.target = [800, 115, 20]; cam.dist = 620; dirty(); return; }
    fitView();
  }

  // ---------------- isolate, the view strip, shaded or a line drawing ----------------
  function isolate(ids) {                                            // (10 Dec: the camera stays where it is; the HUD says ISOLATED, the rest of the tree greys)
    ISO = {}; NISO = 0; (ids || []).forEach(function (i) { if (byId[i] && !ISO[i]) { ISO[i] = 1; NISO++; } });
    if (st.hover && hidden(st.hover)) { st.hover = null; hideTip(); }
    viewChanged(); hiddenHud(); paintTree(); dirty();
  }
  function setStyle(v) { if (v === 'shaded' || v === 'lines') setDisp(v); }
  function setDisp(v) {                                               // the display (top right): SHADED, LINES, X-RAY (all ghosts, the selected parts solid), TRANSPARENT, STRESS
    if (['shaded', 'lines', 'xray', 'see', 'stress'].indexOf(v) < 0) return;
    st.disp = v; st.style = v === 'lines' ? 'lines' : 'shaded'; st.col = v === 'stress' ? 'stress' : 'material';
    if (st.hover && hidden(st.hover)) { st.hover = null; hideTip(); }
    viewChanged(); legend(); dirty();
  }
  function viewChanged() {
    cameraNav.state(st.view,st.ortho);
    [].forEach.call($('disp').querySelectorAll('button'), function (b) { b.setAttribute('aria-pressed', b.getAttribute('data-v') === st.disp ? 'true' : 'false'); });
  }
  $('disp').addEventListener('click', function (e) { var b = e.target.closest('button[data-v]'); if (b) recordDisplay((b.title || b.getAttribute('data-v')) + ' view', function () { setDisp(b.getAttribute('data-v')); }); });

  var TW=null;
  var cameraNav=CADViews.mount($('vc'),{
    frontX:!zUp(),view:goView,orbit:orbit,project:setOrtho,
    home:()=>flyTo(VIEWS.iso[0],VIEWS.iso[1],st.ortho,''),
    start:()=>{if(AS)AS.manualCamera=true;land();closeDrops();}
  });
  var CUBE={};
  for(const [key,d] of Object.entries(cameraNav.directions)){
    const pole=d[0]===0 && d[2]===0;
    CUBE[key]=pole?[90,d[1]*89.9]:[Math.atan2(d[2],d[0])/D,Math.asin(d[1]/Math.hypot(...d))/D];
  }
  const displayToggle=$('display-toggle');
  function closeDisplay(){displayToggle.setAttribute('aria-expanded','false');}
  displayToggle.onclick=()=>{displayToggle.setAttribute('aria-expanded',String(displayToggle.getAttribute('aria-expanded')!=='true'));};
  $('display-options').addEventListener('click',e=>{if(e.target.closest('button'))closeDisplay();});
  document.addEventListener('pointerdown',e=>{if(!e.target.closest('#tools'))closeDisplay();});
  $('tools').addEventListener('keydown',e=>{if(e.key==='Escape'){e.stopPropagation();closeDisplay();displayToggle.focus();}});
  function setOrtho(on) { if(!TW && st.ortho===!!on)return; if(TW){fly();TW=null;} if(AS){AS.manualCamera=true;AS.projection=!!on;} st.ortho = !!on; viewChanged(); dirty(); }          // switch projection from the current camera
  function goView(k) { var v = CUBE[k]; if (v) flyTo(v[0], v[1], st.ortho, k, XR && !hidden(XR) ? [XR] : null); }
  function camNow() { return { yaw: cam.yaw, pitch: cam.pitch, dist: cam.dist, target: cam.target.slice() }; }
  function camSet(c) { cam.yaw = c.yaw; cam.pitch = c.pitch; cam.dist = c.dist; cam.target = c.target.slice(); }
  function flyTo(yaw, pitch, orth, view, list, least) {                     // the camera moves in 300 ms (eased) to yaw / pitch (degrees; null: as it is), fitted to list (or the board)
    var a = camNow(); land();
    if (yaw != null) { cam.yaw = yaw * D; cam.pitch = pitch * D; st.ortho = orth; st.view = view || ''; }
    fitView(list || undefined, least);
    var b = camNow(), w = (b.yaw - a.yaw) % (2 * Math.PI); b.yaw = a.yaw + (w > Math.PI ? w - 2 * Math.PI : w < -Math.PI ? w + 2 * Math.PI : w);          // (the short way round)
    camSet(a); TW = { a: a, b: b, t0: performance.now() }; viewChanged(); dirty();
  }
  function fly() {                                                   // (in frame: the camera where the flight is now; true while it is not over)
    if (!TW) return false;
    var k = Math.min(1, (performance.now() - TW.t0) / 300), e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(2 - 2 * k, 3) / 2, a = TW.a, b = TW.b;
    cam.yaw = a.yaw + (b.yaw - a.yaw) * e; cam.pitch = a.pitch + (b.pitch - a.pitch) * e; cam.dist = a.dist * Math.pow(b.dist / a.dist, e);
    for (var i = 0; i < 3; i++) cam.target[i] = a.target[i] + (b.target[i] - a.target[i]) * e;
    if (k >= 1) { TW = null; cam.yaw = Math.atan2(Math.sin(cam.yaw), Math.cos(cam.yaw)); }
    return !!TW;
  }
  function land() { if (TW) { camSet(TW.b); TW = null; cam.yaw = Math.atan2(Math.sin(cam.yaw), Math.cos(cam.yaw)); dirty(); } }          // (a drag, a zoom or a new flight: the flight ends where it was going)

  // ---------------- (10 Dec) the shortcut sheet (?), tooltips 'Name · K' from the one SHORTCUTS map, the XYZ triad (bottom left, it follows the camera) ----------------
  let keysSheet=null;
  function openShortcuts(){
    if(!keysSheet){
      keysSheet=document.createElement('dialog');keysSheet.id='keys-sheet';keysSheet.className='keys-sheet';keysSheet.setAttribute('aria-labelledby','keys-title');
      const row=(k,v)=>'<tr><td><kbd>'+esc(k)+'</kbd></td><td>'+esc(v)+'</td></tr>';
      const keys=['fit','hide','transparent','xray','isolate','showAll','section','select','move','rotate','measure','markup','remove','clear','undo','redo','help'].map(c=>row(SHORTCUTS[c][0],SHORTCUTS[c][1])).join('');
      const tree=[['↑ ↓','Move and select'],['Shift ↑ ↓','Extend'],[(macDepth?'⌘':'Ctrl')+' ↑ ↓','Move only'],['Space','Add or remove'],['→ ←','Open · close'],['Enter','Fit'],['Shift F10','Menu']].map(r=>row(...r)).join('');
      const mouse=[['Click','Select'],[(macDepth?'⌘':'Ctrl')+' or Shift click','Add or remove'],['Shift click a row','Range'],['Alt click · hold','Parts under the cursor'],['Double click','Fit'],['Right click','Menu'],['Drag','Orbit'],['Shift or right drag','Pan'],['Wheel','Zoom']].map(r=>row(...r)).join('');
      keysSheet.innerHTML='<header><h2 id="keys-title">Shortcuts</h2><button type="button" class="ib" data-close title="Close · Esc" aria-label="Close">'+UIKit.icon('close')+'</button></header>'+
        '<div class="keys-cols"><section><h3>Keys</h3><table>'+keys+'</table></section><section><h3>Browser</h3><table>'+tree+'</table><h3>Mouse</h3><table>'+mouse+'</table></section></div>';
      document.body.append(keysSheet);
    }
    if(!keysSheet.open)BoardDialogs.open(keysSheet,{x:keysSheet.querySelector('[data-close]'),dirty:false});          // (11 Dec: the dialog standard, dialogs.js)
  }
  for(const b of document.querySelectorAll('#vt [data-tool]')){const c=b.dataset.tool;if(SHORTCUTS[c]){b.title=tipOf(c);b.setAttribute('aria-label',SHORTCUTS[c][1]);}}
  $('secb').title=tipOf('section');if($('pen')){$('pen').title=tipOf('markup');}$('pclose').title=tipOf('clear');$('pclose').setAttribute('aria-label','Clear selection');
  for(const [id,cmd,keys] of [['pundo','undo','Control+Z Meta+Z'],['predo','redo','Control+Shift+Z Meta+Shift+Z Control+Y']])if($(id)){$(id).title=tipOf(cmd);$(id).setAttribute('aria-keyshortcuts',keys);}          // (Markup's Undo and Redo: 'Name · K' like every other tooltip, and the keys work8.js takes)
  const triad=document.createElementNS('http://www.w3.org/2000/svg','svg');
  triad.id='triad';triad.setAttribute('viewBox','-21 -21 42 42');triad.setAttribute('aria-hidden','true');$('view').append(triad);
  let triadKey='';
  function drawTriad(){                                              // red X, green Y, blue Z: the project's axes as the camera sees them
    const A=camAxes(),key=A[0].concat(A[1]).map(v=>v.toFixed(3)).join(',');
    if(key===triadKey)return;triadKey=key;
    const axes=[[1,0,0],[0,1,0],[0,0,1]].map((e,i)=>({i,x:dot(e,A[0])*13,y:-dot(e,A[1])*13,z:dot(e,A[2])})).sort((a,b)=>a.z-b.z);
    triad.innerHTML=axes.map(a=>'<line x1="0" y1="0" x2="'+a.x.toFixed(1)+'" y2="'+a.y.toFixed(1)+'" stroke="'+AXC[a.i]+'" stroke-width="2" stroke-linecap="round"/>'+
      '<text x="'+(a.x*1.42).toFixed(1)+'" y="'+(a.y*1.42+2.8).toFixed(1)+'" fill="'+AXC[a.i]+'" text-anchor="middle">'+AXL[a.i]+'</text>').join('')+'<circle r="1.6"/>';
  }

  // ---------------- the right side: the part's sheet (PART) and the work dashboard's tabs ACTIVITY and ISSUES (work8.js fills them) ----------------
  var SIDE = { tab: 'activity', back: 'activity', live: false }, SIDE_KEY = 'folding-board-side';
  function sideOpen(open, keep) {
    $('side').classList.toggle('folded', !open); $('sfold').setAttribute('aria-expanded', open ? 'true' : 'false'); $('sfold').title = open ? 'Fold the panel' : 'Open the panel'; $('sfold').setAttribute('aria-label', $('sfold').title);
    if (keep && SIDE.live) { try { localStorage.setItem(SIDE_KEY, open ? 'open' : 'folded'); } catch (e) { /* storage blocked: this visit only */ } }
    refitScene();
    dirty();
  }
  function sideTab(t) {
    if (t === 'issues') t = 'activity';          // (6 Dec: the issues are cards on the ACTIVITY board)
    SIDE.tab = t; if (t !== 'part') SIDE.back = t;
    [].forEach.call($('stabs').querySelectorAll('button'), function (b) { b.setAttribute('aria-pressed', b.getAttribute('data-t') === t ? 'true' : 'false'); });
    $('pane-activity').hidden = t !== 'activity'; if (!DESK.matches) $('panel').hidden = t !== 'part';
    if (t === 'part' && !window.matchMedia('(min-width:821px)').matches && SIDE.fold) SIDE.fold(false, false);          // (a tablet: the part's panel is in this section: open it)
    if (window.BoardWork && window.BoardWork.tab) window.BoardWork.tab(t);
  }
  function sideLive(on) {
    if(SIDE.live===!!on)return;
    SIDE.live=!!on;
    if(!on)return;
    let open=true;
    try{open=localStorage.getItem(SIDE_KEY)!=='folded';}catch(e){/* this visit only */}
    sideOpen(open || !!SELP,false);
  }
  $('stabs').addEventListener('click', function (e) { var b = e.target.closest('button[data-t]'); if (!b) return; e.stopPropagation(); sideTab(b.getAttribute('data-t')); sideOpen(true, true); });
  $('sfold').addEventListener('click', function (e) { e.stopPropagation(); sideOpen($('side').classList.contains('folded'), true); });
  (function () {                                                      // (6 Dec; 9 Dec 23:40 the other way round) the ACTIVITY section on top, the chat right below it with the message box at the bottom.
    var d = $('hdiv'), sd = $('side'), key = 'folding-board-activity';          // The line between them sizes the chat: drag it; the height is kept on this device; a double click resets.
    // (10 Dec, tasks lane) the activity always stays slightly open: its group rows (needs you, running, done) never fold away, so no caret and no header fold
    function keep() { try { localStorage.setItem(key, JSON.stringify({ h: sd.classList.contains('chsz') ? Math.round($('chat').getBoundingClientRect().height) : 0 })); } catch (e) { /* this visit only */ } }
    function fold() { sd.classList.remove('lowfold'); dirty(); }
    function set(h) {
      if (!h) { sd.classList.remove('chsz'); sd.style.removeProperty('--chh'); fold(); return; }
      var max = sd.getBoundingClientRect().height - $('stabs').parentNode.offsetHeight - $('hdiv').offsetHeight - 2;          // (11 Dec: the activity folds to its two rows, the title and the row of icons)
      sd.classList.add('chsz'); sd.style.setProperty('--chh', Math.round(Math.max(sd.classList.contains('chat-min') ? 0 : 120, Math.min(max, h))) + 'px');
    }
    // (11 Dec) three states: 'closed' (the default: ACTIVITY is its title and its row of icons, the chat fills the panel), 'one' (an icon
    // opened only its group), 'all' (the line dragged down: every group)
    function mode(m, g) {
      sd.classList.toggle('act-closed', m === 'closed'); sd.classList.toggle('act-one', m === 'one');
      document.querySelectorAll('#pane-activity .act-sel').forEach(function (x) { x.classList.remove('act-sel'); });
      if (m === 'one' && g) g.classList.add('act-sel');
      // (13 Dec) the chat's height the owner dragged stays while switching groups; a closed ACTIVITY gives the chat the panel again, and a group
      // opened where that height would leave it under 160 px opens at its own height
      var chh = parseFloat(sd.style.getPropertyValue('--chh')) || 0, room = sd.getBoundingClientRect().height - $('stabs').parentNode.offsetHeight - $('hdiv').offsetHeight - chh;
      if (m === 'closed' || (sd.classList.contains('chsz') && room < 160)) { sd.classList.remove('chsz'); sd.style.removeProperty('--chh'); }
      SIDE.mode = m; dirty();
    }
    SIDE.setMode = mode;
    function chatHead() { var t = $('chtitle'), c = $('chat').querySelector('.chh'); return (t ? t.offsetHeight : 0) + (c ? c.offsetHeight : 0) + 1; }
    function chatMin(on) { sd.classList.toggle('chat-min', !!on); var b = $('chopen'); if (b) b.hidden = !on; }          // (the chat folded to its header)
    SIDE.chatMin = chatMin;
    var co = $('chopen'); if (co) co.addEventListener('click', function (e) { e.stopPropagation(); chatMin(false); set(0); mode('closed'); });
    var v = null; try { v = JSON.parse(localStorage.getItem(key) || 'null'); } catch (e) { /* no storage, or an old value: the default */ }
    fold(); mode('closed');          // (closed by default, whatever height was kept)
    SIDE.fold = function (on, kept) { fold(); if (kept) keep(); };

    d.addEventListener('pointerdown', function (e) {
      e.preventDefault(); e.stopPropagation(); var bot = $('chat').getBoundingClientRect().bottom, y0 = e.clientY; d.classList.add('on');
      // (11 Dec) a press alone changes nothing; dragging DOWN from a closed ACTIVITY shows every group.
      // (13 Dec) the line follows the pointer both ways in every state, never all the way to the top by itself: an open group stays open and only
      // gets more or less room (it scrolls); nothing closes while dragging. Only a release with ACTIVITY pulled up to its two rows closes it.
      function mv(ev) {
        if (SIDE.mode === 'closed') { if (ev.clientY - y0 > 24) mode('all'); else return; }
        var h = bot - ev.clientY, head = chatHead();
        if (h < head + 40) { chatMin(true); set(head); return; }          // pulled down to its header: the chat folds, ACTIVITY has the panel
        chatMin(false); set(h);
      }
      function up() {
        window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up); d.classList.remove('on');
        if (SIDE.mode === 'closed' || sd.classList.contains('chat-min')) return;
        var room = $('chat').getBoundingClientRect().top - $('stabs').parentNode.getBoundingClientRect().bottom;
        if (room < 24) mode('closed'); else keep();          // (released with ACTIVITY pulled up to its two rows: closed)
      }
      window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
    });
    d.addEventListener('dblclick', function (e) { e.stopPropagation(); chatMin(false); set(0); mode('closed'); try { localStorage.removeItem(key); } catch (e2) { /* nothing kept */ } });
  })();
  (function () {                                                      // (11 Dec) the folded strip's chat icon: the replies that came while the chat was out of sight
    var b = $('schat'), n = b && b.querySelector('b'), seen = 0, boot = true, still = 0, t1 = 0; if (!b) return;
    // (12 Dec) only the replies that arrive after the page has opened are new. work8.js draws the chat once the 3D is up, and its history lands
    // a moment later (the console's stream replays the conversation, a project's first poll brings its messages): while the page opens, what the
    // list shows counts as seen, until it has had its history and stayed still for 1.5 s (with no history: 10 s after its first drawing, the most)
    function count() { return document.querySelectorAll('#chl .cm2.co').length; }
    function shown() { var sd = $('side'); return !sd.classList.contains('folded') && !sd.classList.contains('chat-min') && $('chat').getClientRects().length > 0; }
    function settle() {
      var l = $('chl'); clearTimeout(still); if (!l.firstChild) return;          // (not drawn yet)
      if (!t1) t1 = Date.now(); var left = 10000 - (Date.now() - t1); if (left <= 0) { boot = false; return; }
      still = setTimeout(function () { boot = false; }, l.querySelector('.cm2') ? Math.min(1500, left) : left);
    }
    function sync(list) {
      var c = count(); if (boot) { seen = c; if (list) settle(); } else if (shown() || c < seen) seen = c;
      var u = c - seen; n.textContent = u ? (u > 99 ? '99+' : String(u)) : ''; n.hidden = !u; b.classList.toggle('has', !!u);
      b.title = u ? u + ' new in the chat' : 'Chat'; b.setAttribute('aria-label', b.title);
    }
    new MutationObserver(function () { sync(true); }).observe($('chl'), { childList: true, subtree: true });
    new MutationObserver(function () { sync(false); }).observe($('side'), { attributes: true, attributeFilter: ['class'] });
    b.addEventListener('click', function (e) {
      e.stopPropagation(); sideOpen(true, true);
      var o = $('chopen'); if (o && !o.hidden) o.click();          // (a chat folded to its header opens too)
      var k = 0; (function go() { var t = $('cht'); if (t) t.focus(); sync(false); if (t && document.activeElement !== t && ++k < 20) setTimeout(go, 60); })();          // (11 Dec: again until the panel has opened; one try at 80 ms missed on a busy machine)
    });
    sync(false);
  })();
  $('side').addEventListener('click', function () { if ($('side').classList.contains('folded')) sideOpen(true, true); });

  // ---------------- a picture of the view (with an overlay drawn over it), the view itself (to save and restore it) ----------------
  function snapshot(overlay, maxW) {
    frame(true);                                                      // a fresh picture now (the drawing buffer is kept)
    var k = Math.min(1, (maxW || 1600) / cv.width), c = document.createElement('canvas'); c.width = Math.round(cv.width * k); c.height = Math.round(cv.height * k);
    var g = c.getContext('2d'); g.drawImage(cv, 0, 0, c.width, c.height); if (overlay) g.drawImage(overlay, 0, 0, c.width, c.height);
    return c.toDataURL('image/png');
  }
  function viewpoint() {
    const [,up,dir]=camAxes(),d=dir.map(n=>-n),eye=addv(cam.target,dir,cam.dist);
    const r=a=>a.map(v=>Math.round(v*1000)/1000);
    var bcf = { camera_view_point: r(eye), camera_direction: r(d), camera_up_vector: r(up) };
    if (st.ortho) bcf.view_to_world_scale = Math.round(2 * cam.dist * Math.tan(cam.fov / 2) * 10) / 10; else bcf.field_of_view = Math.round(cam.fov / D * 10) / 10;
    return { camera: dict({ type: st.ortho ? 'orthogonal' : 'perspective' }, bcf), app: { upAxis:zUp()?'Z':'Y',yaw: cam.yaw, pitch: cam.pitch, dist: cam.dist, target: cam.target.slice(), fov: cam.fov, ortho: st.ortho },
             view: st.view || (st.ortho ? 'orthographic' : 'free'), fold: st.u, frame: st.x, steer: st.steer || undefined, spin: st.spin || undefined, kit: KIT, rear: REAR, col: st.col, style: st.style, isolated: Object.keys(ISO), hidden: Object.keys(HID), selected: SELP ? SELP.id : null,
             review: WS==='design' ? reviewState() : undefined,
             transparent: Object.keys(TR), xray: XR ? XR.id : null, xrayStress: XR && XRS ? true : undefined,
             units: PROJECT ? 'mm · '+(zUp()?'Z':'Y')+' up · project coordinates' : 'mm; y up; x from the rear axle towards the front; z to the right; riding pose' };
  }
  function seenView() {                                              // the view as the person sees it when parts go on a message: sent beside it (never shown), for the agent to draw again
    const c = coverOf(), shift = (c.bottom - c.top) / c.H;          // (a docked panel moves the view's centre: coverShift)
    return { view: viewpoint(), revision: reviewIdentity()[1], pose: PROJECT?.pose || undefined, canvas: [Math.round(cv.clientWidth), Math.round(cv.clientHeight)],
             shift: shift ? Math.round(shift * 1000) / 1000 : undefined };
  }
  function dict(a, b) { for (var k in b) a[k] = b[k]; return a; }
  function setViewpoint(vp, opts={}) {                                // opts.keepSelection: a workspace's saved view comes back, the selection stays as it is
    if (!vp) return;
    if(vp.review)validateReview(vp.review);
    const keepIds=opts.keepSelection ? selectedParts.map(p=>p.id) : null;
    XSET=null;
    if(vp.review || WS==='design')restoreReview(vp.review);
    if (vp.kit) setKit(vp.kit); if (vp.rear) setRear(vp.rear); if (vp.col) setCol(vp.col); if (vp.style) setStyle(vp.style);
    if (vp.frame != null) setX(vp.frame); else setFold(vp.fold || 0);
    if (!st.x) { st.steer = MV.steer = +vp.steer || 0; } st.spin = MV.spin = +vp.spin || 0; updatePose(); mechSync(); HID = {}; (vp.hidden || []).forEach(function (i) { HID[i] = 1; }); TR = {}; (vp.transparent || []).forEach(function (i) { TR[i] = 1; }); TW = null;
    ISO = {}; NISO = 0; (vp.isolated || []).forEach(function (i) { if (byId[i]) { ISO[i] = 1; NISO++; } });
    var a = vp.app; if (a) { cam.yaw = a.yaw; cam.pitch = a.pitch; cam.dist = a.dist; cam.target = a.target.slice(); cam.fov = a.fov || cam.fov; st.ortho = !!a.ortho; }
    const previousUp=a?.upAxis || 'Y',different=PROJECT && a && previousUp!==(zUp()?'Z':'Y');
    if(different && vp.camera?.camera_direction){
      const eye=worldToView(nrm(vp.camera.camera_direction.map(n=>-n)));
      cam.yaw=Math.atan2(eye[2],eye[0]);cam.pitch=Math.asin(eye[1]);
    }
    st.view = !different && (CUBE[vp.view] || STRIP[vp.view]) ? vp.view : '';
    var keep = SIDE.tab; const members=(keepIds || vp.review?.selection || [vp.selected]).map(id=>byId[id]).filter(Boolean);
    select(members[0] || null,false,!!keepIds,members);
    groupOffset=vp.review?.groupOffset?.slice() || [0,0,0];flyVals();
    if(vp.review?.xset.length)XSET=Object.fromEntries(vp.review.xset.map(id=>[id,true])); if (keep !== 'part' && SIDE.tab !== keep) sideTab(keep);          // (restoring a view from a tab stays in that tab)
    XR = SELP && vp.xray === SELP.id ? SELP : null; XRS = !!XR && !!vp.xrayStress && !!mapOf(XR);          // X-ray exactly as saved (none saved: off), also when the same part stays selected
    if (st.hover && hidden(st.hover)) { st.hover = null; hideTip(); }
    paint(); legend(); paintTree(); viewChanged(); hiddenHud(); dirty();
  }

  // ---------------- switches, fold ----------------
  function segBind(id, set) {
    var bs = $(id).querySelectorAll('button');
    function mark(v) { [].forEach.call(bs, function (c) { c.setAttribute('aria-pressed', c.getAttribute('data-v') === v ? 'true' : 'false'); }); }
    [].forEach.call(bs, function (b) { b.addEventListener('click', function () { set(b.getAttribute('data-v')); }); });
    return mark;
  }
  function variantChanged() {
    for(const p of parts)if(p.routeGpu)p.g=p.routeGpu[KIT] || p.sourceGpu;
    if(railOpen && railList && railSelect){
      const id=railSelect.value;
      railOptions();
      if(id && byId[id] && !offVariant(byId[id]))railSelect.value=id;
      else {railFocused=false;railView=null;railChoose('',false);}
    }
    const needs=$('activity-needs');
    if(needs){delete needs.dataset.request;needs.replaceChildren();if(!needs.hidden && SIDE.tab==='activity')activityNeeds();}
    makeTree(); buildTree(); if (WS === 'analysis') {caseMaps();loadsSync();} if (WS === 'assembly' && AS) {
      if(AS.key && AS.key!==assemblyVariant()){
        rememberAssemblyView();
        resumeAssemblyView(AS.step.title);
      }else assemblyStep(AS.index,false);
    }
    if (selectedParts.some(offVariant)) chooseParts(selectedParts.filter(p=>!offVariant(p)),'replace',{quiet:true});
    if (SELP) { paint(); reveal(SELP); }
    if (st.hover && hidden(st.hover)) { st.hover = null; hideTip(); }
    if (XR && offVariant(XR)) { XR = null; XRS = false; }
    if (qEl.value && !qRes.hidden) find();
    syncWorkspaceLink();          // (12 Dec: the address follows the kit and the rear in every workspace, so a reload keeps them)
    if(WS==='manufacturing')openManufacturing();
    legend(); hiddenHud(); dirty();
  }
  var markKit = segBind('kit', setKit), markRear = segBind('rear', setRear);
  markKit(KIT); markRear(REAR); if (KITS.length < 2) $('kit').parentElement.hidden = true;          // (12 Dec: the edition's first kit and rear plates; one kit, no switch)
  if (EDITION) { var edTitle = document.querySelector('header h1'); if (edTitle) { edTitle.textContent = EDITION.name; edTitle.title = EDITION.name; } $('cv').setAttribute('aria-label', '3D CAD model of ' + EDITION.name); }
  function setKit(v) { if (KITS.indexOf(v) < 0) return; KIT = v; markKit(v); variantChanged(); }
  function setRear(v) { if (v !== 'frame' && v !== 'plain') return; REAR = v; markRear(v); variantChanged(); }
  function setCol(v) { if (v === 'stress') setDisp('stress'); else if (v === 'material' && st.disp === 'stress') setDisp('shaded'); }
  function setFold(u) { setX(Math.max(0, Math.min(1, +u || 0)) * FOLD_END); }          // (riding 0 to folded 1, as the old slider and saved views have it)
  function setX(x) { st.x = Math.max(0, Math.min(K.fold.length - 1, +x || 0)); st.u = Math.min(1, st.x / Math.max(1,FOLD_END)); fromX(st.x); if (st.x > 0) st.steer = MV.steer = 0; updatePose(); mechSync(); }

  // ---------------- for the work dashboard's markers and pictures (work8.js): parts by id or base id, their box as drawn now, a hover light, a set in X-ray ----------------
  var BC = null, BCV = -1;
  function expand(ids) { var h = {}; (ids || []).forEach(function (i) { (byId[i] ? [byId[i]] : BYB[i] || []).forEach(function (p) { h[p.id] = 1; }); }); return h; }
  function anchorOf(id) {                                            // a part's own surface point (its mesh's vertex nearest its box centre), as drawn now; null when it is not shown
    var p = (byId[id] ? [byId[id]] : BYB[id] || []).filter(function (q) { return !hidden(q); })[0], g = p && p.g; if (!g || !g.pos) return null;
    if (!g.av) {
      var c = [(g.lo[0] + g.hi[0]) / 2, (g.lo[1] + g.hi[1]) / 2, (g.lo[2] + g.hi[2]) / 2], P = g.pos, best = Infinity, bi = 0;
      for (var i = 0; i < g.nv; i++) { var dx = P[i * 3] * QS - c[0], dy = P[i * 3 + 1] * QS - c[1], dz = P[i * 3 + 2] * QS - c[2], d = dx * dx + dy * dy + dz * dz; if (d < best) { best = d; bi = i; } }
      g.av = [P[bi * 3] * QS, P[bi * 3 + 1] * QS, P[bi * 3 + 2] * QS];
    }
    return xfP(partM(p), g.av);
  }
  function listOf(ids) { var h = expand(ids), L = sceneParts().filter(function (p) { return h[p.id]; }), on = L.filter(function (p) { return !offVariant(p); }); return on.length ? on : L; }
  function boxOf(ids) { var L = listOf(ids); return L.length ? bounds(L) : null; }
  function xrayParts(ids) {                                          // a picture's parts solid, the rest ghosts, framed with the board around them (null: off)
    var L = ids && ids.length ? listOf(ids) : []; XR = null; XRS = false;
    XSET = L.length ? {} : null; L.forEach(function (p) { XSET[p.id] = 1; delete HID[p.id]; });
    if (L.length) flyTo(null, null, null, null, L, 520);
    paint(); legend(); hiddenHud(); paintTree(); dirty();
  }

  // ---------------- MECHANISMS (left panel): every movement in the build's kinematics (kin.mech: frames of the sequence, the steering frames, the wheels' spin), one slider each.
  // A joint that needs another one somewhere first is greyed with a one-word hint (the fold: the wheel shifted out). Hover a row: the parts it moves. They replace the ride-to-folded slider ----------------
  var MECH = K.mech && (K.mech.length || PROJECT) ? K.mech : [{ key: 'fold', name: 'Fold', type: 'seq', frames: [0, FOLD_END], range: [0, 180], unit: '°', bodies: [] }], MJ = {}, MV = {};
  MECH.forEach(function (j) { MJ[j.key] = j; MV[j.key] = 0; });
  var SEQJ = MECH.filter(function (j) { return j.type === 'seq'; }).sort(function (a, b) { return a.frames[0] - b.frames[0]; }), KIN_KEY = 'folding-board-kin';
  function seqX() { var x = SEQJ.length ? SEQJ[0].frames[0] : 0; SEQJ.forEach(function (j) { if (MV[j.key] > 0) x = j.frames[0] + MV[j.key] * (j.frames[1] - j.frames[0]); }); return x; }
  function fromX(x) { SEQJ.forEach(function (j) { MV[j.key] = Math.max(0, Math.min(1, (x - j.frames[0]) / Math.max(1e-9, j.frames[1] - j.frames[0]))); }); }
  function free(j) { var n = j.needs || {}; for (var k in n) if (MV[k] != null && Math.abs(MV[k] - n[k]) > 1e-3) return false; return true; }
  function setJ(k, v) {
    var j = MJ[k]; if (!j || !free(j)) return;
    if (j.type === 'seq') { MV[k] = Math.max(0, Math.min(1, v)); setX(seqX()); return; }
    if (j.type === 'steer') st.steer = MV[k] = Math.max(j.range[0], Math.min(j.range[1], v)); else st.spin = MV[k] = v;
    updatePose(); mechSync();
  }
  function stepAt(x) { for (var i = K.steps.length - 1; i >= 0; i--) if (K.steps[i].from <= x + 1e-6) return K.steps[i].key; return ''; }
  function mval(j) { var v = j.type === 'seq' ? j.range[0] + MV[j.key] * (j.range[1] - j.range[0]) : MV[j.key]; return (Math.abs(v) < 10 && j.unit === 'mm' ? v.toFixed(1) : Math.round(v)) + (j.unit === 'mm' ? ' mm' : j.unit || ''); }
  function mechSync() {
    MECH.forEach(function (j) {
      var row = document.querySelector('.km[data-k="' + j.key + '"]'); if (!row) return;
      var on = free(j), inp = row.querySelector('input'), m = MV[j.key];
      inp.disabled = !on; row.classList.toggle('off', !on); inp.value = j.type === 'seq' ? Math.round(m * 1000) : m;
      $('kv-' + j.key).innerHTML = on ? esc(mval(j)) : '<span class="hint">' + esc((j.hint || 'locked').toUpperCase()) + '</span>';
      $('kc-' + j.key).textContent = j.type === 'seq' && m > 0 && m < 1 ? stepAt(st.x) : '';
    });
  }
  function kinOpen(k, open) {
    var b = document.querySelector('.kh[data-ks="' + k + '"]'); if (!b) return; b.setAttribute('aria-expanded', open ? 'true' : 'false'); if (b.nextElementSibling) b.nextElementSibling.hidden = !open;
  }
  function renderKinematics() {
    $('kmb').innerHTML = MECH.map(function (j) {
      var mn = j.type === 'seq' ? 0 : j.range[0], mx = j.type === 'seq' ? 1000 : j.range[1];
      return '<div class="km" data-k="' + esc(j.key) + '" title="' + esc((j.sub || []).join(' · ') + (j.needs ? (j.sub ? ' · ' : '') + 'needs ' + Object.keys(j.needs).map(function (k) { return (MJ[k] ? MJ[k].name : k) + (j.needs[k] ? ' at its end' : ' at rest'); }).join(' and ') : '')) + '">' +
        '<i class="ki">' + svgI(KICON[j.key] ? j.key : 'fold') + '</i><span>' + esc(j.name) + '</span><input type="range" id="km-' + esc(j.key) + '" aria-label="' + esc(j.name) + '" min="' + mn + '" max="' + mx + '" step="1" value="0"><b id="kv-' + esc(j.key) + '"></b><small id="kc-' + esc(j.key) + '"></small></div>';
    }).join('');
    if(PROJECT){
      const axes=PROJECT.adjustments || [];
      if(axes.length)$('kmb').append(projectPositions());
      $('kmb').parentElement.hidden=!MECH.length && !axes.length;
      const configurations=$('kcb');
      const hasKit=parts.some(part=>part.kit),hasRear=parts.some(part=>part.rear);
      $('kit').parentElement.hidden=!hasKit;
      $('rear').parentElement.hidden=!hasRear;
      configurations.querySelectorAll('.project-positions').forEach(el=>el.remove());
      const otherPositions=!axes.length && PROJECT.poses.length>1;
      if(otherPositions)configurations.append(projectPositions());
      configurations.parentElement.hidden=!hasKit && !hasRear && !otherPositions;
      $('kin').hidden=$('kmb').parentElement.hidden && configurations.parentElement.hidden;
    }
  }
  function kinInit(){
    renderKinematics();
    $('kmb').addEventListener('input', function (e) { var k = e.target.id.slice(3), j = MJ[k]; if (j) setJ(k, j.type === 'seq' ? +e.target.value / 1000 : +e.target.value); });
    $('kmb').addEventListener('mouseover', function (e) { var r = e.target.closest('.km'), j = r && MJ[r.getAttribute('data-k')], h = null; if (j && j.bodies && j.bodies.length < K.bodies.length) { h = {}; parts.forEach(function (p) { if (j.bodies.indexOf(p.body) >= 0) h[p.id] = 1; }); } HOVT = h; dirty(); });
    $('kmb').addEventListener('mouseleave', function () { HOVT = null; dirty(); });
    var saved = {}; try { saved = JSON.parse(localStorage.getItem(KIN_KEY) || '{}') || {}; } catch (e) { /* storage blocked */ }
    var MQ = window.matchMedia('(max-width:820px)');
    function place() { var k = $('kin'), to = MQ.matches ? $('view') : $('ws-design'); if (k.parentNode !== to) to.appendChild(k); kinOpen('m', saved.m != null ? saved.m : !MQ.matches); kinOpen('c', !!saved.c); }
    place(); if (MQ.addEventListener) MQ.addEventListener('change', place);
    addEventListener('resize', function () { if (($('kin').parentNode === $('view')) !== MQ.matches) place(); });          // (11 Dec) a resize across 820 px places it too: the media query's own listener alone was lost on the kart page (MECHANISMS stayed in the hidden design panel)
    $('kin').addEventListener('click', function (e) {
      var b = e.target.closest('.kh'); if (!b) return; var k = b.getAttribute('data-ks'), o = b.getAttribute('aria-expanded') !== 'true'; kinOpen(k, o); saved[k] = o;
      try { localStorage.setItem(KIN_KEY, JSON.stringify(saved)); } catch (er) { /* this visit only */ }
    });
    mechSync(); toolUI();
  }

  // ---------------- v5 TOOLS (the icons left in the 3D view): SELECT; MOVE and ROTATE, a gizmo on the selected part (arrows and rings you drag, numbers you type: a preview in
  // this view only, nothing is saved in the CAD; its fly-out: reset, send as feedback to the worker on that part); MEASURE, point to point in mm; SECTION, one clip plane (its
  // arrow drags it; X / Y / Z, flip and its place in the fly-out). Keys: V select, G move, R rotate, M measure; Shift while dragging: whole mm, 15 degrees ----------------
  var ADJ = {}, ADJM = {}, NADJ = 0;
  var MVR = [['X', 'd', 0, 'mm', 100, 0.5, 1], ['Y', 'd', 1, 'mm', 100, 0.5, 1], ['Z', 'd', 2, 'mm', 100, 0.5, 1], ['TURN X', 'r', 0, '°', 180, 1, 5], ['TURN Y', 'r', 1, '°', 180, 1, 5], ['TURN Z', 'r', 2, '°', 180, 1, 5], ['SCALE', 's', 0, '%', 10, 0.5, 1]];
  function adjOf(id) { var a = ADJ[id]; return a ? { d: a.d.slice(), r: a.r.slice(), s: a.s } : { d: [0, 0, 0], r: [0, 0, 0], s: 1 }; }
  function setAdj(p, a) {
    if (!a.d[0] && !a.d[1] && !a.d[2] && !a.r[0] && !a.r[1] && !a.r[2] && Math.abs(a.s - 1) < 1e-6) { delete ADJ[p.id]; delete ADJM[p.id]; }
    else {
      var g = p.g, c = [(g.lo[0] + g.hi[0]) / 2, (g.lo[1] + g.hi[1]) / 2, (g.lo[2] + g.hi[2]) / 2]; if (p.inst) c = xfP(p.inst, c);          // its centre, in the board's frame
      var S = ident(); S[0] = S[5] = S[10] = a.s; S[12] = c[0] * (1 - a.s); S[13] = c[1] * (1 - a.s); S[14] = c[2] * (1 - a.s);
      var M = mul(rotAxis(c, [1, 0, 0], a.r[0]), S); M = mul(rotAxis(c, [0, 1, 0], a.r[1]), M); M = mul(rotAxis(c, [0, 0, 1], a.r[2]), M);
      ADJ[p.id] = a; ADJM[p.id] = mul(trans(a.d[0], a.d[1], a.d[2]), M);
    }
    NADJ = Object.keys(ADJ).length; POSEV++; dirty();
  }
  var TOOL = 'select', MEAS = [], SEC = { on: false, ax: 2, off: 0, flip: false }, GD = null, GZ = $('gz'), FLY = $('fly'), FLYS = $('flys');
  var AXC = UIKit.AXES.color, AXL = UIKit.AXES.label;          // (15 Dec: the axes' colours and letters, ui-kit.js, the same in every view)
  function addv(a, b, k) { return [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k]; }
  function clipV() { if (!SEC.on) return [0, 0, 0, 1]; var s = SEC.flip ? -1 : 1, n = [0, 0, 0]; n[SEC.ax] = s; return [n[0], n[1], n[2], SEC.off * s]; }          // (cut away: n·p > w)
  function clipped(w) { var c = clipV(); return w[0] * c[0] + w[1] * c[1] + w[2] * c[2] > c[3]; }
  function moveSelection(axis,value){
    if(selectedParts.length===1){
      const adj=adjOf(SELP.id);adj.d[axis]=value;setAdj(SELP,adj);return;
    }
    const world=[0,0,0];world[axis]=value-groupOffset[axis];groupOffset[axis]=value;
    for(const part of selectedParts){
      const adj=adjOf(part.id);
      adj.d=addv(adj.d,xfV(inv4(B[part.body]),world),1);
      setAdj(part,adj);
    }
  }
  function setTool(t) {
    if (['select', 'move', 'rotate', 'measure'].indexOf(t) < 0) return;
    if (t !== TOOL) MEAS = [];
    TOOL = t; cv.classList.toggle('meas', t === 'measure'); toolUI(); dirty();
  }
  function reviewIdentity(){
    return [PROJECT_ID,PROJECT?.revision ?? DATA.assembly?.projectRevision ?? null,R.design ?? null,DATA.assembly?.cadSignature ?? null,...(PROJECT?.pose?[PROJECT.pose]:[])];
  }
  function sameReviewModel(identity){
    const current=reviewIdentity();
    // Early review PNGs did not record the named pose. Their default project pose was riding.
    const expected=PROJECT?.pose==='riding' && identity?.length===4 ? current.slice(0,4) : current;
    return JSON.stringify(identity)===JSON.stringify(expected);
  }
  function reviewState(){
    return {version:1,identity:reviewIdentity(),copies:reviewCopies.map(p=>({id:p.id,source:p.reviewSource})),
      adjustments:Object.fromEntries(Object.keys(ADJ).map(id=>[id,adjOf(id)])),selection:selectedParts.map(p=>p.id),
      groupOffset:groupOffset.slice(),xset:Object.keys(XSET || {}),display:st.disp,section:{...SEC}};
  }
  const vector3=v=>Array.isArray(v) && v.length===3 && v.every(Number.isFinite);
  const validAdj=a=>a && vector3(a.d) && vector3(a.r) && Number.isFinite(a.s) && a.s>0;
  function validateReview(state){
    if(state?.version!==1 || !sameReviewModel(state.identity))throw Error('Open the matching project, CAD revision and model pose for this review.');
    const ids=new Set(parts.map(p=>p.id));
    if(!Array.isArray(state.copies) || state.copies.some(c=>!c || !ids.has(c.source) || !/^review-copy-[1-9]\d{0,8}$/.test(c.id)))
      throw Error('Unrecognized review component.');
    for(const c of state.copies){
      if(ids.has(c.id))throw Error('Duplicate component identifier in review.');
      ids.add(c.id);
    }
    const section=state.section;
    if(!section || ![0,1,2].includes(section.ax) || !Number.isFinite(section.off) || typeof section.on!=='boolean' ||
      typeof section.flip!=='boolean')throw Error('Invalid section plane in review.');
    if(!state.adjustments || Array.isArray(state.adjustments) || typeof state.adjustments!=='object' || Object.entries(state.adjustments).some(([id,a])=>!ids.has(id) || !validAdj(a)) ||
      ![state.selection,state.xset].every(a=>Array.isArray(a) && new Set(a).size===a.length && a.every(id=>ids.has(id))) || !vector3(state.groupOffset))
      throw Error('Invalid component placement or selection in review.');
  }
  function addCopy(source,id){
    const number=Number(id.slice('review-copy-'.length));
    nextCopy=Math.max(nextCopy,number+1);
    const p={...source,id,reviewSource:source.id,copyNumber:number};
    byId[id]=p;reviewCopies.push(p);return p;
  }
  function restoreReview(state){
    for(const p of reviewCopies)delete byId[p.id];
    reviewCopies=[];nextCopy=1;ADJ={};ADJM={};NADJ=0;groupOffset=[0,0,0];POSEV++;
    if(state){
      for(const c of state.copies)addCopy(byId[c.source],c.id);
      for(const [id,a] of Object.entries(state.adjustments))setAdj(byId[id],{d:a.d.slice(),r:a.r.slice(),s:a.s});
      const {on,ax,off,flip}=state.section;Object.assign(SEC,{on,ax,off,flip});
      if(state.display && state.display!==st.disp)setDisp(state.display);
    }
    makeTree();buildTree();
  }
  // Cmd/Ctrl-Z also undoes what the viewer shows: hide, X-ray, transparent, isolate, colors and the display mode (8 Dec: it only knew move/copy), and the
  // section cut (13 Dec: Cmd+Z works on everything done in the 3D viewer).
  function displayState(){
    return {hid:Object.keys(HID).sort(),tr:Object.keys(TR).sort(),iso:Object.keys(ISO).sort(),xr:XR?.id||null,xrs:!!XRS,
            xset:XSET?Object.keys(XSET).sort():null,colors:JSON.stringify([...colorOverrides].sort()),disp:st.disp,sec:[SEC.on,SEC.ax,SEC.off,SEC.flip]};
  }
  function restoreDisplay(s){
    HID={};s.hid.forEach(i=>{HID[i]=1;});TR={};s.tr.forEach(i=>{TR[i]=1;});
    ISO={};NISO=0;s.iso.forEach(i=>{if(byId[i]){ISO[i]=1;NISO++;}});
    XR=s.xr&&byId[s.xr]||null;XRS=!!XR&&s.xrs;XSET=s.xset?Object.fromEntries(s.xset.filter(i=>byId[i]).map(i=>[i,1])):null;
    if(JSON.stringify([...colorOverrides].sort())!==s.colors){
      colorOverrides=new Map(JSON.parse(s.colors));
      try{localStorage.setItem(colorKey,JSON.stringify(Object.fromEntries(colorOverrides)));}catch{}
    }
    if(s.disp!==st.disp)setDisp(s.disp);
    if(s.sec){[SEC.on,SEC.ax,SEC.off,SEC.flip]=s.sec;toolUI();}
    paint();paintTree();hiddenHud();legend();dirty();
  }
  function pushDisplay(before,label){
    const after=displayState();
    if(JSON.stringify(before)===JSON.stringify(after))return;
    viewUndo.push({kind:'display',before,after,label});
    if(viewUndo.length>100)viewUndo.shift();
    viewRedo.length=0;historyCommands?.sync();
  }
  function recordDisplay(label,fn){
    const before=displayState(),result=fn();pushDisplay(before,label);return result;
  }
  function recordReview(before,label){
    if(!before)return;
    const after=reviewState();
    if(JSON.stringify([before.copies,before.adjustments])===JSON.stringify([after.copies,after.adjustments]))return;
    viewUndo.push({before,after,label});
    if(viewUndo.length>100)viewUndo.shift();
    viewRedo.length=0;historyCommands?.sync();
  }
  // (13 Dec) one Cmd+Z in every tab: the latest change this tab
  // shows is taken back: what the view shows (anywhere), a part moved in the view (its own model), a force moved on the scenario shown (Analysis); Design
  // then goes back through the CAD history, as before (14 Dec: no Drawings workspace)
  function historyEntry(stack){
    for(let i=stack.length-1;i>=0;i--){
      const a=stack[i];
      if(a.kind==='loads'){if(WS==='analysis' && a.id===LC)return a;continue;}
      if(a.kind==='display' || WS==='design' || sameReviewModel(a.before.identity))return a;
    }
    return null;
  }
  function historyAction(direction,how){
    const top=historyEntry(direction==='undo'?viewUndo:viewRedo);
    if(top?.kind==='display' || top?.kind==='loads')return top;
    if(top && sameReviewModel(top.before.identity))return top;
    if(WS!=='design')return null;
    if(!PROJECT || PROJECT.head!==PROJECT.revision || swapping || railZero || railGpu ||
       suspendedReview || NADJ || reviewCopies.length)return null;
    const action=PROJECT.navigation?.[direction];
    // The shortcut never rewinds CAD this tab did not change (an agent's revision): the timeline buttons still can.
    if(how?.keyboard && action && !ownRevisions.has(PROJECT.head))return null;
    return action;
  }
  function historyFeedback(message){
    if(railOpen)rail.status(message);
    else if(WS==='design')openFeatureRail().then(()=>rail?.status(message));
  }
  async function applyHistory(direction,action){
    if(action.before){          // (a change kept on this page: from the stack it is in, which need not be its top: another tab's changes stay where they are)
      const source=direction==='undo'?viewUndo:viewRedo,dest=direction==='undo'?viewRedo:viewUndo,saved=direction==='undo'?action.before:action.after;
      if(action.kind==='display')restoreDisplay(saved);
      else if(action.kind==='loads')loadsRestore(saved);
      else setViewpoint({...viewpoint(),review:saved});
      const i=source.lastIndexOf(action);if(i>=0)source.splice(i,1);dest.push(action);historyFeedback(direction+' · '+action.label);return;
    }
    const token=document.querySelector('meta[name=project-token]')?.content;
    const r=await fetch(nativeBase+'/move',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':token},
      body:JSON.stringify({base:PROJECT.revision,direction})});
    const result=await r.json();
    if(!r.ok){if(r.status===409)await pollProjectHead();throw Error(result.error||'Could not update CAD history.');}
    ownRevisions.add(result.revision);
    await showProjectRevision(result.revision,'riding',true,'push');
    if(PROJECT.revision!==result.revision){throw Error('Saved CAD history. Reload to see revision '+result.revision+'.');}
    historyFeedback(direction+' · '+action.label);
  }
  function enableHistory(){
    if(historyCommands)return;
    historyCommands=CADTimeline.commands(historyAction,applyHistory,e=>{
      if($('pen')?.getAttribute('aria-pressed')==='true' || document.querySelector('dialog[open]') || GD || drag)return false;
      return true;
    },historyFeedback);
  }
  function reviewDescription(){
    const affected=new Set([...selectedParts.map(p=>p.id),...reviewCopies.map(p=>p.id),...Object.keys(ADJ)]);
    if(!affected.size)return '';
    const format=v=>v.map(n=>Number(n.toFixed(3))).join(', ');
    return 'CAD review on '+reviewIdentity().filter(x=>x!=null).join(' / ')+'. Selected: '+selectedParts.map(labelOf).join(', ')+
      '. Preview placements in each component body frame:\n'+[...affected].map(id=>{
        const p=byId[id],a=adjOf(id);
        return (p?.reviewSource ? id+' (copy of '+p.reviewSource+')' : id)+' · XYZ ['+format(a.d)+'] mm · rotation ['+format(a.r)+'] deg · scale '+a.s;
      }).join('\n');
  }
  function reviewImage(overlay,maxW){
    const png=snapshot(overlay,maxW);
    return WS==='design' ? CADReviewImage.embed(png,viewpoint()) : png;
  }
  const clipboardType='application/x-own-everything-components';
  const clipboardPrefix='Own Everything CAD components\n';
  let lastPaste='',pasteCount=0;
  function clipboardTarget(e){
    return WS==='design' && !e.target.closest?.('input,textarea,select,[contenteditable=true]');
  }
  document.addEventListener('copy',e=>{
    if(!clipboardTarget(e) || !selectedParts.length || !window.getSelection()?.isCollapsed || !e.clipboardData)return;
    const packet=JSON.stringify({identity:reviewIdentity(),items:selectedParts.map(p=>({source:p.reviewSource || p.id,adj:adjOf(p.id)}))});
    e.clipboardData.setData(clipboardType,packet);
    e.clipboardData.setData('text/plain',clipboardPrefix+packet);e.preventDefault();
    lastPaste='';pasteCount=0;closeDepth();
  });
  document.addEventListener('paste',e=>{
    if(!clipboardTarget(e) || !e.clipboardData)return;
    const text=e.clipboardData.getData('text/plain');
    const raw=e.clipboardData.getData(clipboardType) || (text.startsWith(clipboardPrefix) && text.slice(clipboardPrefix.length));
    if(!raw)return;
    e.preventDefault();closeDepth();
    let data;
    try{data=JSON.parse(raw);}catch{return;}
    if(!sameReviewModel(data.identity) || !Array.isArray(data.items) || !data.items.length ||
      data.items.some(item=>!item || !parts.includes(byId[item.source]) || !validAdj(item.adj))){
      $('review-status').textContent='Copy components from this CAD revision.';return;
    }
    const before=reviewState();
    const distance=Math.max(2,Math.min(50,cam.dist*.035));
    pasteCount=raw===lastPaste ? pasteCount+1 : 1;lastPaste=raw;
    const delta=camAxes()[0].map(x=>x*distance*pasteCount);
    const copies=data.items.map(({source,adj})=>{
      while(byId['review-copy-'+nextCopy])nextCopy++;
      const part=addCopy(byId[source],'review-copy-'+nextCopy);
      setAdj(part,{...adj,d:addv(adj.d,xfV(inv4(B[part.body]),delta),1)});
      return part;
    });
    const camera=camNow(),face=st.view;
    land();camSet(camera);st.view=face;
    ISO={};NISO=0;XR=null;XSET=null;
    makeTree();buildTree();chooseParts(copies,'replace',{quiet:true});
    if(st.disp==='xray')XSET=Object.fromEntries(copies.map(p=>[p.id,true]));
    setTool('move');hiddenHud();recordReview(before,'Paste in view');
  });
  $('review-save').onclick=()=>{
    const a=document.createElement('a');a.download=PROJECT_ID+'-review.png';
    a.href=reviewImage($('mk'),1800);a.click();
  };
  $('review-open').onclick=()=>$('review-file').click();
  $('review-file').onchange=async e=>{
    const file=e.target.files[0];e.target.value='';if(!file)return;
    try{
      const vp=CADReviewImage.read(await file.arrayBuffer());validateReview(vp.review);
      const known=new Set([...parts.map(p=>p.id),...vp.review.copies.map(c=>c.id)]);
      if(!['frame','fold','steer','spin'].every(k=>vp[k]===undefined || Number.isFinite(vp[k])) ||
        !vp.app || !vector3(vp.app.target) || ![vp.app.yaw,vp.app.pitch,vp.app.dist,vp.app.fov].every(Number.isFinite) || vp.app.dist<=0 || vp.app.fov<=0 || vp.app.fov>=Math.PI ||
        ![vp.hidden,vp.transparent,vp.isolated].every(v=>Array.isArray(v) && v.every(id=>known.has(id))))throw Error('Invalid saved camera or visibility.');
      setViewpoint(vp);$('review-status').textContent='Opened '+file.name;
    }catch(err){$('review-status').textContent=err.message;}
  };
  $('review-clear').onclick=()=>{
    const before=reviewState();chooseParts(selectedParts.filter(p=>!p.reviewSource),'replace',{quiet:true});for(const p of reviewCopies){delete HID[p.id];delete TR[p.id];delete ISO[p.id];if(XSET)delete XSET[p.id];}
    NISO=Object.keys(ISO).length;if(XSET && !Object.keys(XSET).length)XSET=null;
    restoreReview();setTool('select');hiddenHud();dirty();recordReview(before,'Clear preview');$('review-status').textContent='Preview cleared.';
  };

  function secAt(a) { var b = bounds(null), e = camAxes()[2]; SEC.ax = a; if (b) SEC.off = Math.round((b.lo[a] + b.hi[a]) / 2); SEC.flip = e[a] < 0; }          // (through the middle, the cut facing you)
  function setSection(on) { on = !!on; if (on && !SEC.on) secAt(SEC.ax); SEC.on = on; toolUI(); dirty(); }
  function pxmm(c) { var s = toScreen(c), s1 = s && toScreen(addv(c, camAxes()[0], 1)); return s && s1 ? { s: s, k: Math.hypot(s1[0] - s[0], s1[1] - s[1]) } : null; }          // (pixels per mm there)
  function gzBasis(p) {                                              // the gizmo: the part's centre as drawn, its body's axes, arrows 84 px long
    var g = p.g, B0 = B[p.body]; if (!g || !B0) return null;
    if(selectedParts.length>1){
      if(TOOL==='rotate')return null;
      const box=bounds(selectedParts,false,true),c=box.lo.map((v,i)=>(v+box.hi[i])/2),q=pxmm(c);
      return q && q.k>1e-6 ? {c,s:q.s,L:UIKit.GIZMO_PX/q.k,ax:[[1,0,0],[0,1,0],[0,0,1]]} : null;
    }
    var c = xfP(partM(p), [(g.lo[0] + g.hi[0]) / 2, (g.lo[1] + g.hi[1]) / 2, (g.lo[2] + g.hi[2]) / 2]), q = pxmm(c); if (!q || !(q.k > 1e-6)) return null;
    return { c: c, s: q.s, L: UIKit.GIZMO_PX / q.k, ax: [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map(function (e) { return nrm(xfV(B0, e)); }) };
  }
  function secBasis() {                                              // the plane through the board's box: its outline, its middle and a 70 px arrow along the side cut away
    var b = bounds(null); if (!b) return null;
    var a = SEC.ax, u = (a + 1) % 3, v = (a + 2) % 3, C = [], P0 = [0, 0, 0], n = [0, 0, 0], pu = (b.hi[u] - b.lo[u]) * 0.05, pv = (b.hi[v] - b.lo[v]) * 0.05;
    [[0, 0], [1, 0], [1, 1], [0, 1]].forEach(function (k) { var w = [0, 0, 0]; w[a] = SEC.off; w[u] = k[0] ? b.hi[u] + pu : b.lo[u] - pu; w[v] = k[1] ? b.hi[v] + pv : b.lo[v] - pv; C.push(toScreen(w)); });
    P0[a] = SEC.off; P0[u] = (b.lo[u] + b.hi[u]) / 2; P0[v] = (b.lo[v] + b.hi[v]) / 2; n[a] = SEC.flip ? -1 : 1;
    var q = pxmm(P0), L = q && q.k > 1e-6 ? 70 / q.k : 0;
    return { C: C, s: q && q.s, t: L ? toScreen(addv(P0, n, L)) : null, L: L };
  }
  function f1(v) { return v.toFixed(1); }
  function pts(L) { return L.map(function (q) { return f1(q[0]) + ',' + f1(q[1]); }).join(' '); }
  function arrow(s, t, col, k, i) { return UIKit.arrow(s, t, col, k, i); }          // a line with a head, and a wide clear line over it to grab (k: m move, s section): ui-kit.js
  function wOf(q) { return q && byId[q.id] ? xfP(partM(byId[q.id]),q.point) : null; }
  function measLen(m) { var a = wOf(m.a), b = wOf(m.b); return a && b ? Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]) : 0; }
  function measSvg(m) {
    var wa = wOf(m.a), a = wa && toScreen(wa); if (!a) return '';
    var h = '<circle class="mp" cx="' + f1(a[0]) + '" cy="' + f1(a[1]) + '" r="3.5"/>', wb = wOf(m.b), b = wb && toScreen(wb); if (!b) return h;
    var t = measLen(m).toFixed(1) + ' mm', x = (a[0] + b[0]) / 2, y = (a[1] + b[1]) / 2, w = t.length * 6.8 + 12;
    var xy = ' x1="' + f1(a[0]) + '" y1="' + f1(a[1]) + '" x2="' + f1(b[0]) + '" y2="' + f1(b[1]) + '"/>';          // (12 Dec: a halo in the page's colour under the line, so it reads on a black part too)
    return '<line class="mlh"' + xy + '<line class="ml"' + xy + h + '<circle class="mp" cx="' + f1(b[0]) + '" cy="' + f1(b[1]) + '" r="3.5"/>' +
      '<g class="mlab"><title>x ' + f1(wb[0] - wa[0]) + '  y ' + f1(wb[1] - wa[1]) + '  z ' + f1(wb[2] - wa[2]) + ' mm</title><rect x="' + f1(x - w / 2) + '" y="' + f1(y - 10) + '" width="' + f1(w) + '" height="20" rx="2"/><text x="' + f1(x) + '" y="' + f1(y + 4) + '" text-anchor="middle">' + t + '</text></g>';
  }
  function gzDraw() {                                                // (a frame hook: it follows the camera, the fold and the preview)
    if (!GZ) return;
    var h = '', p = SELP && !hidden(SELP) ? SELP : null, b = p && (TOOL === 'move' || TOOL === 'rotate') ? gzBasis(p) : null;
    if (SEC.on) { var sb = secBasis(); if (sb && sb.C.every(Boolean)) { h += '<polygon class="secp" points="' + pts(sb.C) + '"/>'; if (sb.s && sb.t) h += arrow(sb.s, sb.t, 'var(--mark)', 's', SEC.ax); } }
    if (b && TOOL === 'move') b.ax.forEach(function (a, i) { var t = toScreen(addv(b.c, a, b.L)); if (t) h += arrow(b.s, t, AXC[i], 'm', i); });
    if (b && TOOL === 'rotate') b.ax.forEach(function (a, i) {
      var u = b.ax[(i + 1) % 3], v = b.ax[(i + 2) % 3], R = b.L * 0.8, P = [];
      for (var k = 0; k <= 72; k++) { var t = k / 72 * 2 * Math.PI, q = toScreen(addv(addv(b.c, u, R * Math.cos(t)), v, R * Math.sin(t))); if (!q) return; P.push(q); }
      h += UIKit.ring(P, AXC[i], i);
    });
    if (b) h += UIKit.dot(b.s);
    if (WS === 'analysis') h += PROJECT?nativeLoadSvg():loadsSvg();
    if (PROJECT && WS==='design'){
      const trace=window.BoardWork?.forceTrace?.();
      if(trace)h+=nativeLoadSvg(trace.applied.map(load=>({part:load.part,at:load.atMm,force:load.forceN,rings:load.rings || []})));
    }
    if (WS === 'assembly' && AS) h += assemblyArrows()+wiringMarks();
    MEAS.forEach(function (m) { h += measSvg(m); });
    GZ.innerHTML = h;
  }
  function gzDown(e) {                                               // a drag on an arrow or a ring: along that axis on the screen, or round the gizmo's centre
    var hd = e.target.closest && e.target.closest('[data-g]'); if (!hd || e.button > 0) return;
    var k = hd.getAttribute('data-g'), i = +hd.getAttribute('data-i'), r = cv.getBoundingClientRect(), m0 = [e.clientX - r.left, e.clientY - r.top], G;
    if (k === 'f' || k === 'c') {          // (12 Dec: a foot moved on its deck, or its pad sized)
      G = WS === 'analysis' && LDS ? loadGrab(k, i, +hd.getAttribute('data-c'), m0) : null; if (!G) return;
      // (ANA2, checker: a finger's drag stopped after a few moves) the layer is drawn again every frame, so the grip pressed is soon gone from the page and a
      // finger's moves lost their target: the layer itself, which stays, takes the pointer until it is let go (and #gz's touch-action keeps the page still)
      G.pid = e.pointerId; try { GZ.setPointerCapture(e.pointerId); } catch (er) { /* the window still hears a mouse */ }
      G.loads = loadsSnap();          // (13 Dec: the whole drag is one change, taken back with Cmd+Z)
    }
    else if (k === 's') { var sb = secBasis(); if (!sb || !sb.s || !sb.t) return; G = { k: k, u: [sb.t[0] - sb.s[0], sb.t[1] - sb.s[1]], L: sb.L, off0: SEC.off, view: displayState() }; }
    else {
      var b = SELP && gzBasis(SELP); if (!b) return; G = { k: k, i: i, a0: selectedParts.length>1 ? {d:groupOffset.slice()} : adjOf(SELP.id), s: b.s };
      if (k === 'm') { var t = toScreen(addv(b.c, b.ax[i], b.L)); if (!t) return; G.u = [t[0] - b.s[0], t[1] - b.s[1]]; G.L = b.L; }
      else { G.ang = Math.atan2(m0[1] - b.s[1], m0[0] - b.s[0]); G.acc = 0; G.sg = dot(b.ax[i], camAxes()[2]) > 0 ? -1 : 1; }          // (a ring facing you turns the other way on the screen)
    }
    if(k==='m'||k==='r')G.before=reviewState();
    G.m0 = m0; GD = G; e.preventDefault(); e.stopPropagation(); hideTip(); land(); document.body.classList.add('gzdrag');
    window.addEventListener('pointermove', gzMove); window.addEventListener('pointerup', gzUp); window.addEventListener('pointercancel', gzUp);
  }
  function gzMove(e) {
    var G = GD; if (!G) return; var r = cv.getBoundingClientRect(), m = [e.clientX - r.left, e.clientY - r.top];
    if (G.k === 'f' || G.k === 'c') { loadDrag(G, m, e.shiftKey); dirty(); return; }
    if (G.k === 'r') {
      if (!SELP) return; var ang = Math.atan2(m[1] - G.s[1], m[0] - G.s[0]), d = ang - G.ang; d = Math.atan2(Math.sin(d), Math.cos(d)); G.ang = ang; G.acc += d;
      var deg = G.sg * G.acc / D; deg = e.shiftKey ? Math.round(deg / 15) * 15 : Math.round(deg);
      var a = adjOf(SELP.id); a.r[G.i] = G.a0.r[G.i] + deg; setAdj(SELP, a);
    } else {
      var u = G.u, l2 = u[0] * u[0] + u[1] * u[1]; if (l2 < 9) return;
      var mm = ((m[0] - G.m0[0]) * u[0] + (m[1] - G.m0[1]) * u[1]) / l2 * G.L; mm = e.shiftKey ? Math.round(mm) : Math.round(mm * 10) / 10;
      if (G.k === 's') SEC.off = Math.round((G.off0 + mm * (SEC.flip ? -1 : 1)) * 10) / 10;
      else if (SELP) { moveSelection(G.i,Math.round((G.a0.d[G.i] + mm) * 10) / 10); }
    }
    flyVals(); dirty();
  }
  function gzUp() { if(GD?.before)recordReview(GD.before,GD.k==='m'?'Move in view':'Rotate in view');if(GD?.loads)loadsRecord(GD.loads,GD.k==='c'?'Resize a force patch':'Move a force patch');if(GD?.view)pushDisplay(GD.view,'Move the section');GD = null; document.body.classList.remove('gzdrag'); window.removeEventListener('pointermove', gzMove); window.removeEventListener('pointerup', gzUp); window.removeEventListener('pointercancel', gzUp); }
  if (GZ) GZ.addEventListener('pointerdown', gzDown);
  if (GZ) GZ.addEventListener('lostpointercapture', function (e) { if (GD && GD.pid === e.pointerId) gzUp(); });          // (a foot's drag ends with its pointer, however it ends)
  function measureClick(x, y) {                                      // MEASURE: a click is a point on the model (it follows the fold); two points, their distance
    var h = raycast(x, y); if (!h) return false;
    var q = { id: h.id, point: h.point }, m = MEAS[MEAS.length - 1];
    if (m && !m.b) m.b = q; else { MEAS.push({ a: q, b: null }); if (MEAS.length > 5) MEAS.shift(); }
    toolUI(); dirty(); return true;
  }
  function svgI(name) { return UIKit.icon(name); }          // (the kit's icons, ui-kit.js)
  function flyTop(b) { return b ? $('vt').offsetTop + b.offsetTop + 'px' : '12px'; }
  function toolUI() {                                                // the icons' state and the fly-outs beside them
    if (!FLY) return;
    [].forEach.call(document.querySelectorAll('#vt [data-tool]'), function (b) { b.setAttribute('aria-pressed', b.getAttribute('data-tool') === TOOL ? 'true' : 'false'); });
    $('secb').setAttribute('aria-pressed', SEC.on ? 'true' : 'false');
    var h = '', mv = TOOL === 'move';
    if ((mv || TOOL === 'rotate') && !SELP) h = '<small>SELECT A PART</small>';
    else if (TOOL==='rotate' && selectedParts.length>1) h='<small>Select one component to rotate</small>';
    else if (mv || TOOL === 'rotate') h = [0, 1, 2].map(function (i) { return UIKit.axisField(i, { id: 'gf' + i, step: mv ? '0.1' : '1', title: mv ? 'mm' : 'degrees' }); }).join('') +          // (15 Dec: ui-kit.js, as the printer's bed)
      '<small>' + (mv ? 'MM' : 'DEG') + '</small>' + UIKit.flyButton('reset', 'Reset') + UIKit.flyButton('send', 'Send', 'send', 'Send as feedback') +
      (NADJ > (ADJ[SELP.id] ? 1 : 0) ? UIKit.flyButton('all', 'Reset all', 'resetAll', 'Reset all moved parts') : '') + '<small id="gzmsg"></small>';
    else if (TOOL === 'measure') h = MEAS.length ? '<small id="mres"></small>' + UIKit.flyButton('mclear', 'Clear', 'clear') : '<small>CLICK 2 POINTS</small>';
    FLY.innerHTML = h; FLY.hidden = !h; FLY.style.top = flyTop(document.querySelector('#vt [data-tool="' + TOOL + '"]'));
    FLYS.hidden = !SEC.on;
    if (SEC.on) {
      FLYS.innerHTML = [0, 1, 2].map(function (i) { return '<button type="button" class="ab" data-ax="' + i + '" aria-pressed="' + (SEC.ax === i) + '" style="color:' + AXC[i] + '" title="' + AXL[i] + '">' + AXL[i] + '</button>'; }).join('') +
        '<span class="fr"><input id="sf" type="number" step="1" title="mm"><small>MM</small></span>' + UIKit.flyButton('flip', 'Flip');
      FLYS.style.top = flyTop($('secb'));
    }
    flyVals();
  }
  function flyVals() {                                               // (the numbers, unless the owner is typing in that field)
    var a = SELP ? adjOf(SELP.id) : null, ae = document.activeElement;
    [0, 1, 2].forEach(function (i) { var f = $('gf' + i); if (f && a && ae !== f) f.value = TOOL === 'move' ? (selectedParts.length>1 ? groupOffset[i] : a.d[i]).toFixed(1) : String(Math.round(a.r[i])); });
    var sf = $('sf'); if (sf && ae !== sf) sf.value = String(Math.round(SEC.off * 10) / 10);
    var mr = $('mres'), m = MEAS[MEAS.length - 1]; if (mr) mr.textContent = m && m.b ? measLen(m).toFixed(1) + ' MM' : '1 POINT';
  }
  if (FLY) {
    let beforeInput=null;
    FLY.addEventListener('focusin',e=>{if(e.target.matches('[data-f]'))beforeInput=reviewState();});
    FLY.addEventListener('change',e=>{if(e.target.matches('[data-f]')){
      recordReview(beforeInput,TOOL==='move'?'Move in view':'Rotate in view');beforeInput=reviewState();
    }});
    FLY.addEventListener('input', function (e) {
      var i = e.target.getAttribute('data-f'), v = e.target.value; if (i == null || !SELP || v === '' || !isFinite(+v)) return;
      if(TOOL==='move')moveSelection(+i,Math.max(-2000,Math.min(2000,+v)));
      else {const adj=adjOf(SELP.id);adj.r[+i]=Math.max(-720,Math.min(720,+v));setAdj(SELP,adj);}
    });
    FLY.addEventListener('click', function (e) {
      var b = e.target.closest('[data-a]'); if (!b || b.disabled) return; var a = b.getAttribute('data-a'), msg = function (t, ti) { var x = $('gzmsg'); if (x) { x.textContent = t; x.title = ti || ''; } };
      const before=(a==='reset'||a==='all')?reviewState():null;
      if (a === 'reset' && SELP) { for(const p of selectedParts)setAdj(p,{d:[0,0,0],r:[0,0,0],s:1});groupOffset=[0,0,0];toolUI(); }
      else if (a === 'all') { groupOffset=[0,0,0]; ADJ = {}; ADJM = {}; NADJ = 0; POSEV++; dirty(); toolUI(); }
      if(before)recordReview(before,'Reset view placement');
      else if (a === 'mclear') { MEAS = []; toolUI(); dirty(); }
      else if (a === 'send' && SELP) {
        if (!(window.BoardWork && BoardWork.feedback)) { msg('NOT LIVE', 'Needs v10/work/serve.py'); return; }
        var p = SELP; b.disabled = true; msg('…');
        BoardWork.feedback({id:p.reviewSource || p.id,sources:[...new Set(selectedParts.map(q=>q.reviewSource || q.id))],description:reviewDescription(),snapshot:reviewImage($('mk'),1400)})
          .then(function (who) { msg('SENT', 'Sent to ' + who + '. Preview only: the CAD is unchanged.'); b.disabled = false; })
          .catch(function (er) { msg('NOT SENT', String(er && er.message || er)); b.disabled = false; });
      }
    });
    FLYS.addEventListener('click', function (e) { var b = e.target.closest('[data-ax]'); if (b) { recordDisplay('Section axis', function () { secAt(+b.getAttribute('data-ax')); toolUI(); dirty(); }); return; } if (e.target.closest('[data-a="flip"]')) recordDisplay('Flip the section', function () { SEC.flip = !SEC.flip; dirty(); }); });
    let beforeCut=null;          // (13 Dec) a typed position of the cut: one change, from the field's focus to its change
    FLYS.addEventListener('focusin', function (e) { if (e.target.id === 'sf') beforeCut = displayState(); });
    FLYS.addEventListener('change', function (e) { if (e.target.id === 'sf' && beforeCut) { pushDisplay(beforeCut, 'Move the section'); beforeCut = displayState(); } });
    FLYS.addEventListener('input', function (e) { var v = e.target.value; if (e.target.id === 'sf' && v !== '' && isFinite(+v)) { SEC.off = +v; dirty(); } });
    $('vt').addEventListener('click', function (e) { var b = e.target.closest('[data-tool]'); if (b) setTool(b.getAttribute('data-tool')); else if (e.target.closest('#secb')) recordDisplay('Section', function () { setSection(!SEC.on); }); });
  }

  // ---------------- v5 WORKSPACES (the rail, left): DESIGN (the parts, the selected part, mechanisms), LOADS, STRESS (cases, results), PARTS & SHOP (what to buy, where, prices),
  // MAKE (the cut and printed parts, PCBWay's confirm list). A dot on an icon: work runs there now (work8.js: activity) ----------------
  var KICON = { shift: 1, fold: 1, stand: 1, steer: 1, spin: 1 };          // (the motions with an icon of their own in the kit, ui-kit.js; any other: fold's)
  var WS = 'design', WSD = { design: 'Design', analysis: 'Analysis', manufacturing: 'Manufacturing', assembly: 'Assembly' }, WS_KEY = 'folding-board-ws', DESK = window.matchMedia('(min-width:821px)'), STAUTO = false;
  function wsPickIcon(w){                                             // (11 Dec) the phone's workspace select shows the workspace's own rail icon: one function, one icon
    const pick=$('as-mobile'),svg=$('rail').querySelector('[data-ws="'+w+'"] svg');
    if(!pick)return;pick.dataset.ws=w;
    if(!svg){pick.style.backgroundImage='';return;}
    const icon=svg.cloneNode(true);
    for(const [k,v] of [['xmlns','http://www.w3.org/2000/svg'],['fill','none'],['stroke',getComputedStyle(pick).color],['stroke-width','1.4'],['stroke-linecap','round'],['stroke-linejoin','round']])icon.setAttribute(k,v);
    pick.style.backgroundImage='url("data:image/svg+xml,'+encodeURIComponent(icon.outerHTML)+'")';
  }
  new MutationObserver(()=>wsPickIcon(WS)).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});          // (its ink follows the theme)
  const panel=$('panel');
  new ResizeObserver(()=>{
    if(DESK.matches || panel.hidden)return;
    const css=getComputedStyle(panel);
    const height=panel.querySelector('.ph').offsetHeight+$('pb').offsetHeight+parseFloat(css.paddingTop)+parseFloat(css.paddingBottom);
    document.body.style.setProperty('--part-sheet-height',Math.ceil(height+2)+'px');
  }).observe($('pb'));
  function placePanel() {                                            // (desktop: the Inspector dock below the Browser and its splitter, always shown, so a selection never moves the rows; narrower: the PART tab)
    var p = $('panel'), d = DESK.matches, to = d ? $('ws-design') : $('side'); if (p.parentNode !== to) to.insertBefore(p, d ? $('psplit').nextSibling : $('pane-activity'));
    p.hidden = d ? false : SIDE.tab !== 'part'; $('psplit').hidden = !d; inspApply(); paint();
  }
  // (10 Dec, round 3) The dock's height is the owner's (the always-shown dock took 30 % of the column from the Browser, rows or not): the splitter above it.
  // Drag it; all the way down the dock folds to its title line (a selection still names itself there; a click on that line unfolds it); a double click
  // resets; on the keyboard the arrows move it, Home folds it, End makes it the tallest and Enter folds and unfolds it. The Browser keeps at least 35 % of
  // the column (CSS). Kept on this device under 'inspector-h'. A selection changes neither height, so no row moves under the pointer (R4).
  const INSP={h:0,fold:true,KEY:'inspector-h',FOLD_AT:56};          // (11 Dec: no 'No selection' box: folded to its title line by default; the owner unfolds it)          // (h: the dock's height in px, 0 = the default: 30 % of the column, 150 to 300 px)
  // (12 Dec) every visit opens with the dock folded to its title line, also when it was left open: nothing is selected yet, so an open dock would be the
  // empty box that was removed ('No selection'). Only its height is read back: a click on the title line opens it as tall as it was left. A selection
  // still never folds, unfolds or resizes it (R4: no row moves under the pointer)
  try{const v=JSON.parse(localStorage.getItem(INSP.KEY) || 'null');if(v)INSP.h=Math.max(0,+v.h || 0);}catch(e){/* the default */}
  function inspKeep(){try{if(!INSP.h && INSP.fold)localStorage.removeItem(INSP.KEY);else localStorage.setItem(INSP.KEY,JSON.stringify({h:Math.round(INSP.h),fold:INSP.fold}));}catch(e){/* this visit only */}}
  function inspApply(){
    const wsd=$('ws-design'),p=$('panel');
    if(INSP.h)wsd.style.setProperty('--insp-h','min('+Math.round(INSP.h)+'px,65%)');else wsd.style.removeProperty('--insp-h');
    p.classList.toggle('folded',DESK.matches && INSP.fold);
    $('psplit').setAttribute('aria-valuenow',String(INSP.fold || !wsd.clientHeight ? 0 : Math.round(100*p.offsetHeight/wsd.clientHeight)));
  }
  function inspSet(h){if(h<INSP.FOLD_AT)INSP.fold=true;else{INSP.fold=false;INSP.h=h;inspApply();INSP.h=Math.min(h,$('panel').offsetHeight);}inspApply();}          // (dragged past the most: the height it shows)
  $('psplit').addEventListener('pointerdown',e=>{
    if(e.button)return;e.preventDefault();const sp=$('psplit'),bottom=$('panel').getBoundingClientRect().bottom,h0=INSP.h;sp.classList.add('on');sp.focus({preventScroll:true});
    const mv=ev=>inspSet(bottom-ev.clientY),up=()=>{removeEventListener('pointermove',mv);removeEventListener('pointerup',up);removeEventListener('pointercancel',up);sp.classList.remove('on');if(INSP.fold)INSP.h=h0;inspKeep();};          // (folded by the drag: unfolding brings back the height it had before)
    addEventListener('pointermove',mv);addEventListener('pointerup',up);addEventListener('pointercancel',up);
  });
  $('psplit').addEventListener('dblclick',()=>{INSP.h=0;INSP.fold=false;inspApply();inspKeep();});
  $('psplit').addEventListener('keydown',e=>{
    const cur=$('panel').offsetHeight,step=e.shiftKey ? 64 : 16;
    if(e.key==='ArrowUp'){if(INSP.fold){INSP.fold=false;inspApply();}else inspSet(cur+step);}else if(e.key==='ArrowDown'){if(!INSP.fold)inspSet(cur-step);}          // (up from folded: the height it had)
    else if(e.key==='Home'){INSP.fold=true;inspApply();}else if(e.key==='End')inspSet($('ws-design').clientHeight);else if(e.key==='Enter'){INSP.fold=!INSP.fold;inspApply();}else return;
    e.preventDefault();e.stopPropagation();inspKeep();
  });
  $('panel').addEventListener('click',e=>{if($('panel').classList.contains('folded') && e.target.closest('.ph') && !e.target.closest('#pclose')){INSP.fold=false;inspApply();inspKeep();}});
  let designInspection=null,suspendedReview=null;
  function switchInspectionTools(w){
    if(designInspection){
      Object.assign(SEC,designInspection.section);setTool(designInspection.tool);
      MEAS=designInspection.measures;designInspection=null;toolUI();
    }
    if(w==='assembly'||w==='manufacturing'){
      designInspection={tool:TOOL,section:{...SEC},measures:MEAS};
      SEC.on=false;MEAS=[];setTool('select');
    }
  }
  let analysisCamera=null;
  function setWs(w) {
    if(DATA.assembly?.reviewSnapshot)w='assembly';
    if(DATA.assembly?.projectRevision && w==='bom')w='assembly';
    if(w==='bom' || w==='shop' || w==='make'){          // (12 Dec: the BOM is in Manufacturing: an old link, a saved tab or a BOM task opens it on All components)
      w='manufacturing';
      if(WS==='manufacturing')$('method-tab-all')?.click();else mfgOpenAll=true;
    }
    if(w==='drafter')w='design';          // (14 Dec: no Drawings workspace: an old link, a hash change or a call opens Design)
    if(w!=='design' && railOpen)closeFeatureRail();
    if (!WSD[w] || (w === 'assembly' && !DATA.assembly && !PROJECT)) return;
    if(w!==WS && WS==='design' && (reviewCopies.length || NADJ)){          // (Design's preview copies and moves wait for Design; the selection stays)
      suspendedReview=viewpoint();XR=null;XSET=null;ISO={};NISO=0;
    }
    if(w!==WS){closeDepth();closeComponentMenu();setMobileTree(false);}
    if (w !== 'assembly' && AS) {                                    // leaving Assembly: the camera and the pose from before it, the selection as it is now
      rememberAssemblyView();
      dropWiringParts();
      restoreProjectScene();
      var saved = AS.saved, xset = XSET;
      var kit = KIT, rear = REAR;
      AS = null;
      setViewpoint(Object.assign(saved, { kit: kit, rear: rear }), { keepSelection: true });
      XSET = xset; hiddenHud();
    }
    if (!PROJECT && w !== WS) { if (WS === 'analysis' && STAUTO && st.disp === 'stress') setDisp('shaded'); STAUTO = w === 'analysis' && st.disp !== 'stress'; if (STAUTO) setDisp('stress'); }          // (ANALYSIS shows the colours; leaving it puts them back)
    const previous=WS;
    if(previous==='analysis' && w!==previous && analysisCamera){
      land();camSet(analysisCamera.camera);st.view=analysisCamera.view;st.ortho=analysisCamera.ortho;
      analysisCamera=null;viewChanged();
    }
    if(previous==='analysis' && w!==previous)document.dispatchEvent(new Event('cad-hide-geometry-check'));
    if(previous==='manufacturing' && w!==previous){
      closeManufacturing();setCover({top:0,bottom:0});mfgAutoCam=null;          // (13 Dec: the COMPONENTS dock covers nothing elsewhere)
      if(printView){
        TW=null;camSet(printView.camera);st.view=printView.face;viewChanged();
        printView=null;
      }
    }
    if(w==='analysis' && previous!==w){
      land();analysisCamera={camera:camNow(),view:st.view,ortho:st.ortho};
    }
    WS = w;
    if(w==='design' && previous!==w && suspendedReview){const saved=suspendedReview;suspendedReview=null;setViewpoint(saved,{keepSelection:true});}
    $('mobile-tree').hidden=w!=='design';
    if(w!==previous)switchInspectionTools(w);
    document.body.classList.toggle('in-manufacturing',w==='manufacturing');
    document.body.classList.toggle('in-assembly',w==='assembly');
    $('as-mobile').value=w;wsPickIcon(w);document.body.classList.toggle('in-analysis',w==='analysis');
    [].forEach.call($('rail').querySelectorAll('[data-ws]'), function (b) { b.setAttribute('aria-pressed', b.getAttribute('data-ws') === w ? 'true' : 'false'); });
    Object.keys(WSD).forEach(function (k) { $('ws-' + k).hidden = k !== w; });
    $('wst').textContent = WSD[w]; $('tcount').hidden = w !== 'design'; syncExpandAll(); hiddenHud(); if (window.BoardWork && BoardWork.title) BoardWork.title();          // (the tab names the workspace)
    if(w==='manufacturing' && previous!==w){
      land();
      printView={camera:camNow(),face:st.view};
      placeDock();          // (13 Dec) the COMPONENTS dock first: the board is framed in what it leaves free
      flyTo(null,null,null,null,null);mfgAutoCam=TW?TW.b:camNow();openManufacturing();
    }
    if(PROJECT && w==='design' && previous==='assembly')refreshPartFit();
    if(w==='assembly' && PROJECT && !DATA.assembly)loadProjectAssembly();
    if (w === 'assembly' && !AS && DATA.assembly?.story) {
      AS = { identity: ident(), saved: viewpoint(), projection:st.ortho, index: 0, amount: 0, expanded: false, full: true, pass: 0, step: { moves: {} }, show: new Set() };
      if(PROJECT)showProjectAssemblyScene();
      setDisp('shaded');                                             // (10 Dec: entering Assembly keeps the selection)
      setX(0);
      st.steer = MV.steer = st.lean = MV.lean = st.spin = MV.spin = 0;
      updatePose();
      resumeAssemblyView();
      if(!PROJECT && !DATA.assembly.projectRevision && /^https?:$/.test(location.protocol)){
        fetch('/p/folding-board/history/latest').then(function(r){if(r.ok)return r.json();}).then(function(info){
          var a=$('as-working');if(!info || !a)return;a.hidden=!info.working;
          if(info.working){a.textContent='Open the working assembly';a.href='/p/folding-board/history/guide?rev='+info.revision+'#ws=assembly';}
        }).catch(function(){});
      }
    }
    if(w==='analysis' && PROJECT){openProjectAnalysis(previous!==w);}
    if(w!==previous)selectionHere(previous,w);
    legend();
    if (w === 'analysis' && !PROJECT) { if (window.BoardLoads) BoardLoads.open(); else if (!$('ws-loads').firstChild) $('ws-loads').innerHTML = casesHTML(); } else if (window.BoardLoads) BoardLoads.close();
    setTree(true, false);
    if(previous!==w)syncWorkspaceLink();
    if(!PROJECT)try { localStorage.setItem(WS_KEY, w); } catch (e) { /* this visit only */ }
    if (window.BoardWork && BoardWork.refresh) BoardWork.refresh();
    // (11 Dec) the timeline stays closed until the owner opens it (its button, or a component's history)
    dirty();
  }
  // (10 Dec, round 2) A workspace selects only parts it shows: Design's review copies (and the wiring chapter's wires) exist in their own workspace only.
  // Leaving it keeps the parts that exist in the next one (BoardViewer.selection(), the lists and the 3D see only those); going back restores the stored
  // selection, unless another one was made in between (that one stands).
  let storedSelection=null;                                          // {ws, ids, kept}: the workspace, its whole selection, what was kept of it elsewhere
  function selectionHere(previous,w){
    const here=new Set(sceneParts()),same=(a,b)=>a.length===b.length && a.every((p,i)=>p.id===b[i].id);
    if(storedSelection && !same(selectedParts,storedSelection.kept))storedSelection=null;
    if(storedSelection && storedSelection.ws===w){
      const back=storedSelection.ids.map(id=>byId[id]).filter(p=>p && here.has(p));storedSelection=null;
      chooseParts(back,'replace',{quiet:true});return;
    }
    if(selectedParts.every(p=>here.has(p)))return;
    const s=storedSelection || {ws:previous,ids:selectedParts.map(p=>p.id)};
    chooseParts(selectedParts.filter(p=>here.has(p)),'replace',{quiet:true});
    s.kept=selectedParts.slice();storedSelection=s;
  }
  // (10 Dec, tasks lane) a tab's heartbeat: the tasks running for it (work8.js activity(): {tab: [{title, now, paused}]}); hovering or focusing its icon lists them
  var WSL = {}, wsPop = null;
  function wsDots(o) {
    WSL = o || {};
    [].forEach.call($('rail').querySelectorAll('[data-ws]'), function (b) {
      var k = b.getAttribute('data-ws'), L = WSL[k] || [];
      b.classList.toggle('act', L.length > 0); b.title = L.length ? '' : WSD[k];
      if (L.length) b.setAttribute('aria-description', L.length + ' running: ' + L.map(function (t) { return t.title + (t.now ? ', ' + t.now : ''); }).join('; ')); else b.removeAttribute('aria-description');
    });
    if (wsPop && !wsPop.hidden) wsList(wsPop.dataset.ws);
  }
  function wsList(k, b) {
    var L = WSL[k] || [];
    b = b || $('rail').querySelector('[data-ws="' + k + '"]');
    if (!L.length || !b) { if (wsPop) wsPop.hidden = true; return; }
    if (!wsPop) { wsPop = document.createElement('div'); wsPop.className = 'wsl'; wsPop.setAttribute('role', 'tooltip'); wsPop.id = 'wsl'; document.body.appendChild(wsPop); }
    wsPop.dataset.ws = k;
    wsPop.innerHTML = '<b>' + esc(WSD[k]) + ' · ' + L.length + ' running</b>' + L.map(function (t) { return '<p' + (t.paused ? ' class="z"' : '') + '><i></i><span>' + esc(t.title) + '</span>' + (t.now ? '<small>' + esc(t.now) + '</small>' : '') + '</p>'; }).join('');
    var r = b.getBoundingClientRect(); wsPop.hidden = false;
    wsPop.style.left = Math.round(r.right + 6) + 'px'; wsPop.style.top = Math.round(Math.max(6, Math.min(innerHeight - wsPop.offsetHeight - 6, r.top))) + 'px';
  }
  // (12 Dec, coherence walk 18) the icon just clicked lists nothing until the pointer leaves it: its list stayed over the panel that click opened (its
  // first controls: Analysis' scenario, Assembly's section) until the pointer moved. A click's own focus lists nothing either; the keyboard's still does.
  var wsQuiet = null;
  $('rail').addEventListener('pointerdown', function (e) { var b = e.target.closest('[data-ws]'); if (b) { wsQuiet = b.getAttribute('data-ws'); if (wsPop) wsPop.hidden = true; } });
  $('rail').addEventListener('mouseover', function (e) { var b = e.target.closest('[data-ws]'); if (b && b.getAttribute('data-ws') !== wsQuiet) wsList(b.getAttribute('data-ws'), b); });
  $('rail').addEventListener('mouseout', function (e) {
    var to = e.relatedTarget && e.relatedTarget.closest && e.relatedTarget.closest('#rail [data-ws]'), from = e.target.closest('[data-ws]');
    if (from && to !== from) wsQuiet = null;
    if (wsPop && !to) wsPop.hidden = true;
  });
  $('rail').addEventListener('focusin', function (e) { var b = e.target.closest('[data-ws]'); if (b && b.matches(':focus-visible') && b.getAttribute('data-ws') !== wsQuiet) wsList(b.getAttribute('data-ws'), b); });
  $('rail').addEventListener('focusout', function () { if (wsPop) wsPop.hidden = true; });
  function washerRemaining(rings,index,amount){
    return Math.max(0,Math.min(1,1+index-(1-amount)/.55*rings.length));
  }
  function assemblyTravel(op,amount){
    if(!op.offset)return null;
    const stroke=op.prepare?.length?Math.min(1,amount/.45):amount;
    if(!op.waypoints)return {position:op.offset.map(v=>v*stroke),segment:0};
    const path=op.waypoints;
    const lengths=path.slice(1).map((b,i)=>Math.hypot(...sub(path[i],b)));
    let distance=(1-stroke)*lengths.reduce((sum,n)=>sum+n,0);
    for(let i=0;i<lengths.length;i++){
      if(lengths[i]>0 && distance<=lengths[i]){
        return {position:addv(path[i],sub(path[i+1],path[i]),distance/lengths[i]),segment:i};
      }
      distance-=lengths[i];
    }
    return {position:path.at(-1),segment:Math.max(0,path.length-2)};
  }
  function remainingArrow(route){
    const op=AS.op,travel=AS.travel;
    if(!travel || route.length<2)return route;
    const seat=op.withdraw?route[0]:route.at(-1);
    if(op.offsets && !op.waypoints && route.length===2){          // (9 Dec) each part along its own approach: its arrow shrinks by the same share
      const far=op.withdraw?route[1]:route[0],k=Math.hypot(...travel.position)/Math.max(1e-9,Math.hypot(...op.offset));
      const now=addv(seat,sub(far,seat),k);
      return op.withdraw?[now,far]:[now,seat];
    }
    const next=op.withdraw?route.length-1-travel.segment:travel.segment+1;
    return [addv(seat,travel.position,1),...route.slice(next)];
  }
  function assemblySetAmount(amount) {
    AS.amount=amount;AS.travel=assemblyTravel(AS.op,amount);
    var phase=$('as-phase');if(phase && AS.op && AS.op.prepare)phase.textContent=phaseLabel(AS.op,amount);
    if($('as-explode')){$('as-explode').textContent=amount?'Seated position':'Start position';$('as-explode').setAttribute('aria-pressed',String(!!amount));}
    var open=AS.op.poseClose ? amount : (AS.op.pose==='hingeOpen' ? 1 : 0);
    if(AS.hingeAmount!==open){
      AS.hingeAmount=open;
      AS.setup=null;
      if(open){
        AS.setup={};
        Object.entries(DATA.assembly.hingeJoints).forEach(function(entry){
          var joint=entry[1];
          AS.setup[entry[0]]=rotAxis(joint.centre,[0,0,1],joint.angle*open);
        });
      }
    }
  }

  function assemblyVariant(){return PROJECT || DATA.assembly?.reviewSnapshot && DATA.assembly.variants.project ? 'project' : KIT+'-'+REAR;}
  const assemblyViews=new Map();
  function rememberAssemblyView(){
    if(!AS?.op)return;
    assemblyViews.set(AS.key,{
      chapter:AS.index,step:AS.sub,amount:AS.amount,elapsed:AS.elapsed,ended:AS.ended,
      full:AS.contact?true:AS.full,projection:st.ortho,view:st.view,
      camera:AS.manualCamera && !AS.contact ? camNow() : null
    });
  }
  function resumeAssemblyView(previousTitle){
    const saved=assemblyViews.get(assemblyVariant());
    if(!saved){
      if(previousTitle){
        const sections=DATA.assembly.story.variants[assemblyVariant()];
        const index=sections.findIndex(section=>section.title===previousTitle);
        assemblyStep(Math.max(0,index),false,-1);
      }else{
        const q=new URLSearchParams(location.hash.slice(1));
        assemblyLink(q.get('chapter'),q.get('step'),q.get('sub'),q.get('fromPublished'));
      }
      return;
    }
    AS.projection=saved.projection;
    assemblyStep(saved.chapter,false,saved.step);
    AS.full=saved.full;AS.elapsed=saved.elapsed;AS.ended=saved.ended;
    assemblySetAmount(saved.amount);viewScopeLabel();
    if(saved.ended)$('as-play').textContent='Replay section';
    else if(saved.elapsed)$('as-play').textContent='Resume section';
    if(saved.camera){
      AS.manualCamera=true;TW=null;camSet(saved.camera);st.view=saved.view;viewChanged();
    }else assemblyCamera();
    dirty();
  }
  function syncWorkspaceLink(){
    if(!window.BoardViewer?.ready || !/^https?:$/.test(location.protocol))return;
    const q=new URLSearchParams(location.hash.slice(1));
    const kitChanged=!PROJECT && ((q.has('kit') && q.get('kit')!==KIT) || (q.has('rear') && q.get('rear')!==REAR));
    q.set('ws',WS);
    if(!PROJECT){q.set('kit',KIT);q.set('rear',REAR);}          // (12 Dec: in every workspace: YOURS chosen in BOM left kit=public from Assembly, and a reload brought back the public kit)
    const place=WS==='assembly' && AS?.op ? {chapter:AS.index,step:AS.sub} :
      WS==='manufacturing' ? assemblyViews.get(assemblyVariant()) : null;
    if(place || kitChanged){          // (another kit: the other kit's assembly place goes with it)
      for(const field of ['chapter','step','sub','fromPublished'])q.delete(field);
      if(place){q.set('chapter',place.chapter+1);q.set('step',place.step+1);}
    }
    const hash='#'+q;
    if(hash!==location.hash)history.replaceState(null,'',hash);
  }
  function assemblyLink(chapter,step,legacySub,sourceId) {
    var sections=DATA.assembly.story.variants[assemblyVariant()];
    var c=Math.max(0,Math.min(sections.length-1,(parseInt(chapter,10)||1)-1));
    var n=step==null && legacySub!=null ? sections[c].ops.findIndex(function(o){return o.source.includes(Number(legacySub)-1);}) : (Number(step)||0)-1;
    if(sourceId===undefined)sourceId=new URLSearchParams(location.hash.slice(1)).get('fromPublished');
    if(sourceId && DATA.assembly.releaseSteps){
      var indices=DATA.assembly.releaseSteps[KIT+'-'+REAR][c][(Number(step)||1)-1] || [];
      var mapped=sections[c].ops.findIndex(function(o){return o.ids.includes(sourceId) && o.source.some(function(i){return indices.includes(i);});});
      if(mapped>=0)n=mapped;
    }
    assemblyStep(c,false,n);
  }
  function assemblyStep(index, play, substep) {
    var key=assemblyVariant(), steps=DATA.assembly.story.variants[key];
    var chapter=Math.max(0,Math.min(steps.length-1,index));
    var old=AS.index===chapter ? AS.sub : -1;
    if(AS.key!==key) AS.fitIndex=assemblyFitIndex(steps);
    if(AS.key!==key || !AS.wiringParts){dropWiringParts();AS.wiringParts=wiringParts(key);for(const p of AS.wiringParts)byId[p.id]=p;}
    AS.key=key; AS.index=chapter; AS.step=steps[chapter];
    AS.sub=Math.max(-1,Math.min(AS.step.ops.length-1,substep==null ? (old==null?-1:old) : substep));
    var overview=AS.sub===-1, op=AS.op=overview?AS.step.overview:AS.step.ops[AS.sub];
    AS.detailAxes=op.offset?jointDetailAxes(op):op.wiring?.kind==='wire'?camAxes(...assemblyAngles(op.camera)):null;
    var recipe=DATA.assembly.variants[key][chapter];
    AS.contact=null;AS.full=op.wiring?.kind!=='wire';AS.manualCamera=false;AS.pass++;AS.playing=false;AS.elapsed=0;AS.ended=false;
    assemblySetAmount(!op.accessHold && ((op.offset && !op.withdraw) || op.poseClose) ? 1 : 0);
    var checked=(op.toolChecks||[]).map(function(t){return t.id;});
    AS.active=new Set(op.mechanismIds || (op.ids.length?op.ids:checked.length?checked:op.context));
    AS.mates=new Set(op.context);
    var bits=atob(op.scene);
    AS.show=new Set(DATA.assembly.story.parts.filter(function(id,i){return bits.charCodeAt(i>>3)&(1<<(i%8));}));
    const moving=bounds(op.ids.map(id=>byId[id]).filter(Boolean),false,true);
    AS.movingSpan=moving?Math.max(...sub(moving.hi,moving.lo)):0;
    $('as-fit-count').hidden=!AS.fitCount;
    $('as-fit-count').textContent=AS.fitCount+(AS.fitCount===1?' fit check open':' fit checks open');
    $('as-step').innerHTML = steps.map(function (s,i) {return '<option value="'+i+'">'+(i+1)+'. '+esc(s.title)+'</option>';}).join('');
    $('as-step').value = chapter;
    $('as-sub').innerHTML='<option value="-1">Section overview</option>'+AS.step.ops.map(function(o,i){
      return '<option value="'+i+'">'+(i+1)+' / '+AS.step.ops.length+' · '+esc(o.action || o.pick || o.text)+'</option>';
    }).join('');
    $('as-sub').value=AS.sub;
    syncWorkspaceLink();
    $('as-prev').disabled=chapter===0 && overview;
    $('as-next').disabled=chapter===steps.length-1 && AS.sub===AS.step.ops.length-1;
    $('as-play').textContent='Play section';
    $('as-play').disabled=!!(op.obstruction || op.accessHold) || !AS.step.ops.length;
    $('as-once').hidden=overview;
    $('as-once').disabled=!!(op.obstruction || op.accessHold) || !(op.offset || op.poseClose);
    $('as-explode').hidden=overview;          // (12 Dec, coherence walk 12: a section overview has no start position, as it has no move to play)
    $('as-explode').disabled=!!(op.obstruction || op.accessHold) || !(op.offset || op.poseClose);
    {          // (12 Dec, coherence walk 12) a disabled control says why, next to it
      const held=!!(op.obstruction || op.accessHold), still=!(op.offset || op.poseClose);
      const why=held?'On hold: see the step above.':!AS.step.ops.length?'Nothing moves in this section: it lays the parts out.':!overview&&still?'Nothing moves in this step.':'';
      $('as-why').textContent=why; $('as-why').hidden=!why;
      $('as-explode').title=held?'On hold':still?'Nothing moves in this step':'';
    }
    $('as-explode').textContent=AS.amount?'Seated position':'Start position';
    $('as-explode').setAttribute('aria-pressed',String(!!AS.amount));
    $('as-full').disabled=false;
    viewScopeLabel();
    var heading=overview?'Assembled section':op.action || op.pick || 'Check the assembly';
    var notes=overview?AS.step.inventory:(op.notes||[]), cue=op.caption || (notes[0]||'');
    var description='';
    if(op.prepare && op.offset)description+='<p id="as-phase" class="aw-field">'+phaseLabel(op,AS.amount)+'</p>';
    if(op.fixture)description+='<p><a id="fixture-link" target="_blank" rel="noopener">Print full-size fixture ↗</a></p>';
    if(op.accessHold || op.obstruction)description='<p class="aw-fit"><strong>Hold this step.</strong> '+esc(op.holdCue || op.fitMessage || op.accessHold)+'</p>';
    else if(op.holdCue)description+='<p class="aw-fit"><strong>Hold point.</strong> '+esc(op.holdCue)+'</p>';          // (10 Dec) a wiring step's hold, as the PDF prints it ('HOLD')
    else if(op.toolHold)description+='<p class="aw-fit"><strong>Before tightening.</strong> '+esc(op.toolHold)+'</p>';
    var specs=op.specs || (op.torqueNm?[op.torqueNm+' N·m']:[]);
    var authored=!overview && op.authored && cue ? '<p class="as-text">'+esc(cue)+'</p>' : '';          // (10 Dec) the agent's step text, in view
    var said=!overview && op.authored ? [op.fastener,op.authoredTool].filter(Boolean).join(' · ') : '';
    $('as-content').innerHTML='<h3>'+esc(heading)+'</h3>'+authored+description+(toolRow(op) || (specs.length?'<small>'+esc(specs.join(' · '))+'</small>':''))+
      (said && toolRow(op) ? '<small>'+esc(said)+'</small>' : '');
    var locatorSlot=$('as-context');if(locatorSlot)locatorSlot.replaceChildren();
    if(op.thumbnail || ((PROJECT || DATA.assembly.projectRevision) && !overview)){
      var thumb=document.createElement('button');thumb.className='as-locator';thumb.type='button';
      thumb.title='Frame the assembled section';
      var img=document.createElement('img');img.alt='Current assembly with this joint marked';if(op.thumbnail)img.src='data:image/webp;base64,'+DATA.assembly.story.thumbnails[op.thumbnail];
      else requestAnimationFrame(function(){assemblyLocator(img,op);});
      var cap=document.createElement('span');cap.textContent='Assembly so far';thumb.append(img,cap);(locatorSlot||$('as-content')).appendChild(thumb);
      thumb.onclick=function(){AS.full=!AS.full;viewScopeLabel();assemblyCamera();dirty();};
    }
    var evidence=op.fitEvidence || [];
    var fitDetails=evidence.length ? '<details><summary>Contact pairs for this move ('+evidence.length+')</summary><ul>'+evidence.map(function(pair,i){
      var measured=Number.isFinite(pair.pathVolume)?pair.pathVolume:pair.volume;
      var kind=Number.isFinite(pair.pathVolume)?' during insertion':' seated';
      var size=Number.isFinite(measured)?' · '+(measured<.001?'&lt;0.001':Number(measured.toPrecision(3)))+' mm³'+kind:' · Check path';
      return '<li><button type="button" class="btn" aria-pressed="false" data-contact="'+i+'">'+esc(labelOf(byId[pair.moving]))+' / '+esc(labelOf(byId[pair.obstacle]))+size+'</button></li>';
    }).join('')+'</ul></details>' : '';
    var toolSources=new Map();
    (op.toolChecks||[]).forEach(function(t){
      if(t.source && /^https:\/\//.test(t.source) && t.model)toolSources.set(t.source,t.model);
      if(t.extensionSource && /^https:\/\//.test(t.extensionSource) && t.extension)toolSources.set(t.extensionSource,t.extension);
    });
    var sourceLinks=toolSources.size?'<details><summary>Tool specifications</summary><ul>'+Array.from(toolSources,function(pair){
      return '<li><a href="'+esc(pair[0])+'" target="_blank" rel="noopener noreferrer">'+esc(pair[1])+'</a></li>';
    }).join('')+'</ul></details>':'';
    var detailNotes=notes.slice();if(cue && !overview && !detailNotes.includes(cue))detailNotes.unshift(cue);if(op.accessHold)detailNotes.push(op.accessHold);if(op.fitMessage)detailNotes.push(op.fitMessage);if(op.fitNote)detailNotes.push(op.fitNote);
    var wiringFiles=AS.step.wiring?wiringLinks(key):'';
    $('as-extra').innerHTML = wiringFiles+(detailNotes.length?'<details><summary>Step details</summary>'+detailNotes.map(function(t){return '<p>'+esc(t)+'</p>';}).join('')+'</details>':'')+AS.fitIndex+fitDetails+sourceLinks+
      (recipe.items.length ? '<details><summary>Parts for this chapter</summary><ul class="as-parts">'+recipe.items.map(function(item){
        var ids=chapterParts(item.name);          // (10 Dec: a row of the one row model: it selects its parts and follows the selection; 13 Dec: a click shows the part below the 3D view, asPart)
        return '<li'+(ids.length?' data-members="'+esc(JSON.stringify(ids))+'" data-key="asm:'+esc(item.name)+'" data-name="'+esc(item.name)+'"':'')+'>'+item.qty+' × '+esc(item.name)+(item.file?' · '+esc(item.file):'')+'</li>';}).join('')+'</ul></details>':'');
    syncLists(false);
    const download=$('as-pdf');
    if(DATA.assembly.reviewSnapshot){
      const url=DATA.assembly.reviewSnapshot.downloads[key];
      download.hidden=!url;
      if(url){download.href=url;download.download='Assembly-'+key+'.pdf';download.textContent='Download assembly PDF';}
      else download.removeAttribute('href');
    }else if(PROJECT){
      download.download=PROJECT.name+' - Assembly - r'+PROJECT.revision+'.pdf';
      download.href=PROJECT_PATH+'history/manual.pdf?rev='+PROJECT.revision+'&name='+encodeURIComponent(download.download);          // (12 Dec, NEXT 5.4: the server names the file as the link does)
    }else if(!(DATA.assembly.pdf||{})[key] && !DATA.assembly.projectRevision){          // (12 Dec, the public example: no guide PDF shipped, no link)
      download.hidden=true;download.removeAttribute('href');
    }else{
      download.hidden=false;
      var pdf=DATA.assembly.pdf[key],http=/^https?:$/.test(location.protocol);
      if($('as-pdf').dataset.file!==pdf){$('as-pdf').dataset.file=pdf;$('as-pdf').textContent='Download assembly PDF';}
      $('as-pdf').download=(EDITION ? EDITION.name : 'Folding Board V9')+' Assembly - '+key+(DATA.assembly.projectRevision?' - r'+DATA.assembly.projectRevision:'')+'.pdf';
      $('as-pdf').href=orderURL({folder:'Assembly'},pdf)+(http?'?download=1&name='+encodeURIComponent($('as-pdf').download):'');          // (12 Dec, NEXT 5.4: saved under the link's name, not the server's file name)
      if(DATA.assembly.projectRevision)$('as-pdf').href='/p/folding-board/history/manual.pdf?rev='+DATA.assembly.projectRevision+'&variant='+encodeURIComponent(key)+'&name='+encodeURIComponent($('as-pdf').download);
    }
    pdfWatch(download);
    var fixtureLink=$('fixture-link');if(fixtureLink && op.fixture){fixtureLink.hidden=download.hidden;if(!download.hidden)fixtureLink.href=$('as-pdf').href.replace(/[?&]download=1/,'').replace(/[?&]name=[^&#]*/,'')+(op.fixturePage?'#page='+op.fixturePage:'');}          // (the PDF shown, not saved: no download, no name)
    AS.elecFocus=null;AS.elecBox=null;AS.wireColor=null;AS.elecCamera=null;
    if(window.BoardWiring)BoardWiring.step({key:key,index:chapter,sub:AS.sub,op:op,section:AS.step,sections:steps,wiring:DATA.assembly.story.wiring?.[key]||null,
      energy:DATA.assembly.wiring?.[key]?.energy||null,tools:DATA.assembly.tools||null});          // (11 Dec) the guide's Electronics (wiring.js): its sections, schematic and electrical steps
    assemblyCamera();
    dirty();
    if (play) assemblyPlay();
  }
  // (12 Dec: the Download assembly PDF did not download, even in a new tab) a CAD revision's guide PDF is made in the background
  // (work/board_pdf.py; 91 to 100 s from cold, 12 Dec): the link says how far it is
  // (the pages drawn), a click while it is made downloads it by itself when it is ready, a ready one downloads at once from the click (a native link);
  // the same link opened in a tab shows the progress there and then downloads. A published file (/order/) is always ready: nothing to watch.
  const PDFW={url:'',state:'',status:null,want:false,timer:0,ask:0,saved:0};
  function pdfWatch(link){
    const url=link.getAttribute('href')||'';
    if(PROJECT || !/^https?:$/.test(location.protocol) || !/\/history\/manual\.pdf\?/.test(url)){          // (a project's link is downloads.js's)
      if(PDFW.url){clearTimeout(PDFW.timer);Object.assign(PDFW,{url:'',state:'',status:null,want:false,timer:0});pdfShow(link);}
      return;
    }
    if(url===PDFW.url){pdfShow(link);if(!PDFW.timer && PDFW.state!=='ready' && PDFW.state!=='failed')pdfAsk(false);return;}
    clearTimeout(PDFW.timer);Object.assign(PDFW,{url,state:'',status:null,want:false,timer:0});
    pdfShow(link);pdfAsk(false);          // (only its state: a look starts no build; the dashboard prepares the newest revision's PDFs itself)
  }
  function pdfAsk(explicit,retry){
    const url=PDFW.url,n=++PDFW.ask;clearTimeout(PDFW.timer);PDFW.timer=0;
    fetch(url+'&status=1'+(explicit?'&request=1':'')+(retry?'&retry=1':''),{headers:{Prefer:'respond-async'},cache:'no-store'})
      .then(r=>r.json().catch(()=>({state:'failed',error:'The server gave no answer.'})))
      .then(s=>{
        if(url!==PDFW.url || n!==PDFW.ask)return;
        PDFW.state=s.state||'failed';PDFW.status=s;
        if(PDFW.state==='ready' && PDFW.want){PDFW.want=false;pdfSave(url);}          // (then the link reads 'Download assembly PDF' again: shown after, not before)
        pdfShow($('as-pdf'));
        if(PDFW.state==='ready')return;
        if(PDFW.state==='building' || PDFW.state==='queued')PDFW.timer=setTimeout(()=>{PDFW.timer=0;if(url===PDFW.url && (WS==='assembly' || PDFW.want))pdfAsk(false);},1500);
      })
      .catch(()=>{if(url===PDFW.url)PDFW.timer=setTimeout(()=>{PDFW.timer=0;pdfAsk(false);},4000);});
  }
  function pdfSave(url){          // (the download by itself: a hidden frame loads the ready file, so the page never navigates away)
    let f=$('as-pdf-frame');
    if(!f){f=document.createElement('iframe');f.id='as-pdf-frame';f.hidden=true;f.tabIndex=-1;f.setAttribute('aria-hidden','true');f.title='Assembly PDF download';document.body.append(f);}
    PDFW.saved++;f.src=url+'&file=1&n='+PDFW.saved;
  }
  function pdfShow(link){
    const s=PDFW.status||{},label='Download assembly PDF',busy=!!PDFW.url && (PDFW.state==='building' || PDFW.state==='queued' || (PDFW.want && PDFW.state!=='failed'));
    let text=label;
    const done=busy?Math.min(.99,s.progress!=null?+s.progress:s.expected?(s.elapsed||0)/s.expected:0):0;          // (the pages drawn of those expected, else the time of the last build)
    if(busy){
      text=PDFW.state==='queued'?'PDF queued…':'Preparing PDF… '+Math.round(100*done)+' %'+(s.elapsed?' · '+Math.round(s.elapsed)+' s':'');
      if(PDFW.want)text+=' · downloads when ready';
    }
    if(link.textContent!==text)link.textContent=text;
    if(busy)link.setAttribute('aria-busy','true');else link.removeAttribute('aria-busy');
    link.style.setProperty('--pdf-done',(100*done).toFixed(1)+'%');
    let note=$('as-pdf-note');
    const why=PDFW.url && PDFW.state==='failed' ? 'The PDF could not be made: '+(s.error||'no reason given')+'. Click to try again.' : '';
    if(why && !note){note=document.createElement('p');note.id='as-pdf-note';note.setAttribute('role','alert');link.after(note);}
    if(note){note.hidden=!why;note.textContent=why;}
    // (12 Dec, the lane's checker: "a Cmd-click (or middle-click) on a revision's 'Download assembly PDF' link that is not ready opens no tab and shows
    // nothing for the whole build") until it is ready the link is a plain link to a new tab: its download attribute made Cmd-click, Ctrl-click and a
    // middle click a download that waited for the whole build with nothing to see. Without it they open the browser's own new tab, as 'Open link in new
    // tab' does, and the dashboard answers that tab with its waiting page, which downloads the PDF when it is ready. A ready one downloads from the click.
    const making=!!PDFW.url && PDFW.state!=='ready';
    if(making){
      if(link.hasAttribute('download')){link.dataset.saveAs=link.getAttribute('download');link.removeAttribute('download');}
      if(link.getAttribute('target')!=='_blank'){link.target='_blank';link.dataset.pdfTab='1';}          // (a click that would open it here: a tab too, never the dashboard itself)
    }else{
      if(!link.hasAttribute('download') && link.dataset.saveAs!=null)link.setAttribute('download',link.dataset.saveAs);
      if(link.dataset.pdfTab){link.removeAttribute('target');delete link.dataset.pdfTab;}
    }
  }
  function pdfOpened(){          // (a new tab opened from the link: the build it starts shows its progress on the link here too; that tab downloads it)
    const url=PDFW.url;
    if(url && PDFW.state!=='ready')setTimeout(()=>{if(url===PDFW.url && !PDFW.timer)pdfAsk(false);},700);
  }
  function assemblyScene(o){                                         // (11 Dec, wiring.js) Electronics' 3D: circuit colours, the parts drawn solid (the rest X-ray), what to show or hide, what to frame
    if(!AS)return;
    AS.wireColor=o?.colors || null;
    AS.elecFocus=o?.focus ? new Set(o.focus) : null;
    for(const id of o?.show || [])AS.show.add(id);
    for(const id of o?.hide || [])AS.show.delete(id);
    AS.elecCamera=o?.camera || null;          // (the angle the guide's own wire steps look from)
    if(o && 'frame' in o){
      const b=o.frame && o.frame.length ? boxOf(o.frame) : null;
      AS.elecBox=b ? b.lo.map(v=>v-4).concat(b.hi.map(v=>v+4)) : null;
      if(o.fly && AS.elecBox){AS.manualCamera=false;assemblyCamera();}
    }
    dirty();
  }

  function chapterParts(name){                                       // the parts a chapter's list line names: this chapter's first, else any
    const named=p=>labelOf(p)===name || p.name===name || p.familyName===name;
    const mine=new Set(AS.step.ops.flatMap(o=>o.ids || []).concat(AS.step.overview?.ids || []));
    const here=parts.filter(p=>mine.has(p.id) && named(p));
    return (here.length ? here : parts.filter(named)).filter(p=>!offVariant(p)).map(p=>p.id);
  }
  // (9 Dec) the turning tool, the counterhold and the torque as one icon row (IKEA); (13 Dec) the torque in words, visible on the screen: 'Tighten to 2.5 N·m'
  function toolRow(op){
    // the tools' icons, the kit's (ui-kit.js): hex, spanner, torque, screwdriver; (10 Dec) a drop: the thread locker a step names
    const items=[],seen=new Set();
    for(const t of op.toolChecks||[]){          // (a joint card: the screw's key and the nut's spanner)
      const add=(k,v,title)=>{if(!seen.has(k+v) && seen.size<3){seen.add(k+v);items.push([k,v,title]);}};
      if(t.hexMm)add(t.tool==='hex screwdriver'?'screwdriver':/hex|driver|bit/.test(t.tool||'')?'hex':'spanner',t.hexMm+' mm',t.model||t.tool||'');
      if(t.counterhold && t.driverHexMm)add('hex',t.driverHexMm+' mm','Hex key on the screw head');
    }
    if(op.torqueNm)items.push(['torque','Tighten to '+op.torqueNm+' N·m','']);
    if(op.locker)items.push(['drop',op.locker,'Thread locker on the thread (as the PDF\'s drop chip)']);          // (10 Dec) the step's thread locker, as the PDF prints it
    if(!items.length)return '';
    return '<p class="as-tools">'+items.map(([k,v,title])=>'<span'+(title?' title="'+esc(title)+'"':'')+'>'+UIKit.icon(k)+esc(v)+'</span>').join('')+'</p>';
  }
  function assemblyFitIndex(steps) {
    var count=0, chapters=steps.map(function(c,i){
      var rows=[];
      c.ops.forEach(function(o,j){
        if(!o.obstruction && !o.accessHold && !o.toolHold)return;
        count++;
        rows.push('<li><button type="button" class="btn" data-fit-step="'+i+','+j+'">'+(i+1)+'.'+(j+1)+' · '+esc(o.pick)+'</button></li>');
      });
      return rows.length?'<details><summary>'+esc(c.title)+' ('+rows.length+')</summary><ul>'+rows.join('')+'</ul></details>':'';
    });
    AS.fitCount=count;
    return count?'<details id="as-fit-list"><summary>Open fit checks ('+count+')</summary>'+chapters.join('')+'</details>':'';
  }

  function assemblyArrows(){
    var op=AS.op;
    if(!op || AS.contact || op.obstruction || op.accessHold)return '';
    var target='';
    if((op.prepare || op.preloadCarrier || op.detailIds) && !op.withdraw && AS.amount>.01 && op.arrows?.length){
      var path=op.arrows[0],p=toScreen(path[path.length-1]);
      target=p?'<g class="as-target"><circle cx="'+p[0]+'" cy="'+p[1]+'" r="8" fill="none" stroke="white" stroke-width="4"/><circle cx="'+p[0]+'" cy="'+p[1]+'" r="8" fill="none" stroke="#ad4826" stroke-width="2"/></g>':'';
    }
    var tools=(op.toolChecks||[]).filter(function(t){return t.toolPath;});
    var showMove=op.arrows && op.arrows.length && (op.withdraw ? AS.amount<.99 : AS.amount>.01);
    if(!showMove && !tools.length)return '';
    var lines=target,routes=showMove?op.arrows:[];
    routes.forEach(function(route){
      var world=remainingArrow(route),points=world.map(toScreen);
      if(points.some(function(p){return !p;}))return;
      var a=points[points.length-2],b=points[points.length-1],len=Math.hypot(b[0]-a[0],b[1]-a[1]);
      if(len<3){
        const segment=sub(world.at(-1),world.at(-2)),length=Math.hypot(...segment);
        const depth=dot(segment,camAxes()[2]);
        if(length<.1 || Math.abs(depth)<.9*length)return;
        const outward=depth>0;
        const sign=outward?'<circle r="2" fill="#ab461f"/>':'<path d="M-2.7 -2.7l5.4 5.4m0-5.4l-5.4 5.4" stroke="#ab461f" stroke-width="1.7"/>';
        lines+='<g class="as-direction as-depth" data-depth="'+(outward?'toward':'away')+'"><title>Move '+(outward?'toward':'away from')+' you</title>';
        if(points.length>2)lines+='<polyline points="'+pts(points)+'" fill="none" stroke="#ab461f" stroke-width="2" stroke-dasharray="5 4"/>';
        lines+='<g transform="translate('+b[0]+' '+b[1]+')"><circle r="5" fill="white" stroke="#ab461f" stroke-width="1.4"/>'+sign+'</g></g>';return;
      }
      var dx=(b[0]-a[0])/len,dy=(b[1]-a[1])/len,t=Math.min(15,len*.45),x=b[0]-t*dx,y=b[1]-t*dy;
      var path=pts(points),head=pts([b,[x-t*.42*dy,y+t*.42*dx],[x+t*.42*dy,y-t*.42*dx]]);
      lines+='<g class="as-direction" fill="none"><polyline points="'+path+'" stroke="white" stroke-width="6" stroke-linecap="round"/><polyline points="'+path+'" stroke="#15171a" stroke-width="2.6" stroke-linecap="round"/><polygon points="'+head+'" fill="#15171a" stroke="white" stroke-width="1.4"/></g>';
    });
    if(!showMove || AS.amount<.01)tools.forEach(function(t){
      var points=t.toolPath.map(toScreen);if(points.some(function(p){return !p;}))return;
      var last=points[points.length-1];
      lines+='<g class="as-tool-entry"><polyline points="'+pts(points)+'" fill="none" stroke="#286bb2" stroke-width="2.5" stroke-dasharray="4 3"/><circle cx="'+last[0]+'" cy="'+last[1]+'" r="3" fill="#286bb2"/></g>';
    });
    return lines;
  }

  function wiringMarks(){                                            // (9 Dec) a wire step: its clips (squares), its start (open dot) and end (filled dot), its tag
    const w=AS.op?.wiring;if(!w || w.kind!=='wire' || AS.contact)return '';
    let h='';
    for(const c of w.clips||[]){const p=toScreen(c);if(p)h+='<rect class="as-clip" x="'+f1(p[0]-4)+'" y="'+f1(p[1]-4)+'" width="8" height="8" fill="#fff" stroke="#15171a" stroke-width="1.6"><title>Clip</title></rect>';}
    (w.ends||[]).forEach(function(e,i){const p=toScreen(e.at);if(p)h+='<circle class="as-end" cx="'+f1(p[0])+'" cy="'+f1(p[1])+'" r="4.5" fill="'+(i?'#15171a':'#fff')+'" stroke="#15171a" stroke-width="1.6"><title>'+esc(e.name)+'</title></circle>';});
    const m=w.mid && toScreen(w.mid);
    if(m && w.tag){
      const width=w.tag.length*6.6+14,x=Math.max(width/2+4,Math.min(cv.clientWidth-width/2-4,m[0])),y=Math.max(14,m[1]-34);
      h+='<g class="as-tag"><line x1="'+f1(m[0])+'" y1="'+f1(m[1])+'" x2="'+f1(x)+'" y2="'+f1(y+9)+'" stroke="#15171a" stroke-width="1.4"/>'+
         '<rect x="'+f1(x-width/2)+'" y="'+f1(y-9)+'" width="'+f1(width)+'" height="18" fill="#fff" stroke="#15171a" stroke-width="1.4"/>'+
         '<text x="'+f1(x)+'" y="'+f1(y+4)+'" text-anchor="middle" font-family="JetBrains Mono, monospace" font-weight="500" font-size="11" fill="#15171a">'+esc(w.tag)+'</text></g>';
    }
    return h;
  }
  function wiringFileURL(key,file){
    if(PROJECT)return PROJECT_PATH+'history/wiring/'+encodeURIComponent(file)+'?rev='+PROJECT.revision;
    const spec=DATA.assembly.story.wiring?.[key];
    return orderURL({folder:'Wiring'},(spec?.tag ? spec.tag+'-' : '')+file);
  }
  function wiringLinks(key){                                          // the solve's schematic, cut list and printable carrier, with the wiring chapter
    const files=DATA.assembly.story.wiring?.[key]?.files||{};
    const rows=[['schematic_pdf','Schematic','PDF'],['cut_list','Cut list','CSV'],['carrier','Wire carrier','STL'],['schematic_svg','Schematic','SVG']]
      .filter(r=>files[r[0]]).map(r=>'<a class="btn" href="'+esc(wiringFileURL(key,files[r[0]]))+'"'+(r[2]==='PDF'?' target="_blank" rel="noopener"':' download')+'>'+r[1]+' · '+r[2]+'</a>');
    return rows.length?'<p class="as-wiring-files">'+rows.join(' ')+'</p>':'';
  }

  function assemblyLocator(img,op) {
    if(!AS || AS.op!==op || !img.isConnected)return;
    var saved={yaw:cam.yaw,pitch:cam.pitch,target:cam.target.slice(),dist:cam.dist,full:AS.full,amount:AS.amount};
    var thumb=document.createElement('canvas');thumb.width=320;thumb.height=160;
    try{
      AS.full=true;assemblySetAmount(0);assemblyCamera();frame(true);
      var scale=Math.min(thumb.width/cv.width,thumb.height/cv.height),w=cv.width*scale,h=cv.height*scale;
      thumb.getContext('2d').drawImage(cv,(320-w)/2,(160-h)/2,w,h);img.src=thumb.toDataURL('image/webp');
    }finally{
      AS.full=saved.full;assemblySetAmount(saved.amount);cam.target=saved.target;cam.dist=saved.dist;cam.yaw=saved.yaw;cam.pitch=saved.pitch;dirty();
    }
  }

  function viewScopeLabel(){
    var locator=$('as-context');if(locator)locator.hidden=AS.full;
    var button=$('as-full');button.textContent=AS.full?'Zoom to joint':'Show whole assembly';button.setAttribute('aria-pressed',String(!AS.full));
  }
  function assemblyCamera() {
    var op=AS.op;
    TW=null;st.ortho=AS.projection ?? false;st.view='';
    cameraNav.state(st.view,st.ortho);
    [cam.yaw,cam.pitch]=assemblyAngles(AS.elecCamera || op.camera);
    if (AS.elecBox) { frameAssemblyBox(AS.elecBox,0,0); return; }          // (11 Dec: Electronics frames what its schematic picked)
    if (!op.frame) { fitView(); return; }
    var box=AS.full?(op.wideFrame || op.frame):washerCameraBox()||jointFocusBox(op)||op.frame;
    var slot=$('as-detail'),reserve=0;
    if(slot && AS.full && cv.clientHeight<560 && hasJointDetail(op)){
      slot.hidden=false;
      reserve=Math.min(cv.clientHeight*.45,slot.getBoundingClientRect().height+16);
    }
    var top=AS.full && cv.clientHeight<560 && window.matchMedia('(max-width:820px)').matches ? Math.min(56,cv.clientHeight*.16) : 0;
    frameAssemblyBox(box,reserve,top);
  }

  function washerCameraBox(detail){
    var op=AS.op;
    if(!op.prepare || !op.offset || op.obstruction || op.accessHold || !op.prepArrows)return null;
    // Follow the true washer bounds. Blend the receiving joint into view as the loaded screw starts moving.
    var boxes=op.prepare.map(function(r){return bounds([byId[r.id]],detail);});
    var carrier=bounds([byId[op.carrier || op.ids[0]]],detail);
    var radius=Math.max.apply(null,boxes.map(function(b){return Math.max.apply(null,sub(b.hi,b.lo));}));
    var pad=Math.max(2,radius*.28);
    var start=(op.waypoints||[op.offset])[0], seat=op.prepArrows[0][1].map(function(v,i){return v-start[i];});
    var weight=Math.max(0,Math.min(1,(.54-AS.amount)/.09));weight=weight*weight*(3-2*weight);
    var lo=[],hi=[];
    for(var i=0;i<3;i++){
      var a=Math.min.apply(null,boxes.map(function(b){return b.lo[i];})), b=Math.max.apply(null,boxes.map(function(b){return b.hi[i];}));
      var low=Math.min(a,carrier.lo[i]),high=Math.max(b,carrier.hi[i]);
      lo.push(low+Math.min(0,seat[i]-low)*weight-pad);hi.push(high+Math.max(0,seat[i]-high)*weight+pad);
    }
    return lo.concat(hi);
  }

  function frameAssemblyBox(box,bottom,top){          // (bottom, top: rows kept clear inside the free area; 12 Dec: a docked panel's rows are not free, coverShift centres there)
    var height=Math.max(1,cv.clientHeight),available=Math.max(1,coverOf().free-(bottom || 0)-(top || 0));
    var view=assemblyView(box,cv.clientWidth/available,24);
    // Keep the entire station above the inset on a short canvas.
    view.dist*=height/available;
    cam.dist=clampDist(view.dist);
    var shift=(top || 0)-(bottom || 0);
    cam.target=shift?addv(view.target,camAxes()[1],cam.dist*Math.tan(cam.fov/2)*shift/height):view.target;
    dirty();
  }
  function assemblyView(box,aspect,minimum,axes=camAxes()) {
    const tangent=Math.tan(cam.fov/2);
    const target=[0,1,2].map(i=>(box[i]+box[i+3])/2);
    let distance=1.13*minimum/tangent;
    for(let n=0;n<8;n++){
      const corner=target.map((v,i)=>box[(n&(1<<i)?3:0)+i]-v);
      const extent=Math.max(Math.abs(dot(corner,axes[1])),Math.abs(dot(corner,axes[0]))/Math.max(.1,aspect));
      const depth=st.ortho?0:dot(corner,axes[2]);
      distance=Math.max(distance,depth+1.13*extent/tangent);
    }
    return {target,dist:distance,axes};
  }

  // The assembly compiler specifies yaw/elevation about its saved world +Y pole.
  function assemblyAngles(camera){
    const yaw=camera[0]*D,pitch=camera[1]*D;
    if(!zUp())return [yaw,pitch];
    const d=worldToView([Math.cos(pitch)*Math.cos(yaw),Math.sin(pitch),Math.cos(pitch)*Math.sin(yaw)]);
    return [Math.atan2(d[2],d[0]),Math.asin(d[1])];
  }
  function jointDetailAxes(op){
    // Keep the close-up readable when the main camera looks straight down the shaft.
    const axes=camAxes(...assemblyAngles(op.camera));
    const axis=nrm(op.prepare?.[0]?.fromTip || op.offset),cosine=dot(axes[2],axis);
    if(Math.abs(cosine)<=.75)return axes;
    const side=addv(axes[2],axis,-cosine);
    const lateral=Math.hypot(...side)>.001?nrm(side):axes[0];
    const dir=worldToView(nrm(addv(lateral,axis,Math.sign(cosine)*.7)));
    return camAxes(Math.atan2(dir[2],dir[0]),Math.asin(dir[1]));
  }

  function wiringEnd(op){return op?.wiring?.kind==='wire' && op.wiring.ends?.length ? op.wiring.ends[op.wiring.ends.length-1] : null;}
  function hasJointDetail(op){
    if(op && !AS.contact && wiringEnd(op))return true;
    if(!op || AS.contact || op.obstruction || op.accessHold || !op.offset || !(AS.full || onPrepBench()))return false;
    if(op.prepare || op.detailIds?.length)return true;
    function span(b){return Math.hypot(b[3]-b[0],b[4]-b[1],b[5]-b[2]);}
    if(!op.wideFrame)return false;
    const station=op.wideFrame.slice(3).map((hi,i)=>hi-op.wideFrame[i]);
    return span(op.frame)<.55*span(op.wideFrame) || (AS.movingSpan>0 && AS.movingSpan<.25*Math.max(...station));
  }
  function jointFocusBox(op){
    if(!op.offset || !op.arrows?.length || op.accessHold || op.obstruction)return null;
    const incoming=bounds(op.ids.map(id=>byId[id]).filter(Boolean),true,true);
    if(!incoming)return null;
    const shift=AS.travel?.position||[0,0,0],path=op.waypoints||[op.offset,[0,0,0]];
    const seatedLo=sub(incoming.lo,shift),seatedHi=sub(incoming.hi,shift);
    const radius=Math.max(2,.30*Math.max(...sub(seatedHi,seatedLo)));
    const lo=seatedLo.slice(),hi=seatedHi.slice();
    // Bound the entire real stroke in one frame. Draw the nearby receiver surfaces
    // without fitting the full base around a nut that occupies only a few millimetres.
    for(const delta of path)for(let j=0;j<3;j++){
      lo[j]=Math.min(lo[j],seatedLo[j]+delta[j]);hi[j]=Math.max(hi[j],seatedHi[j]+delta[j]);
    }
    for(const route of op.arrows){
      const seat=op.withdraw?route[0]:route.at(-1);
      for(let j=0;j<3;j++){lo[j]=Math.min(lo[j],seat[j]-radius);hi[j]=Math.max(hi[j],seat[j]+radius);}
    }
    return lo.map(v=>v-radius*.2).concat(hi.map(v=>v+radius*.2));
  }
  function drawJointDetail(){
    var slot=$('as-detail');if(!slot)return;
    var op=AS && AS.op;
    slot.hidden=!hasJointDetail(op);if(slot.hidden)return;
    var caption=slot.querySelector('figcaption'),canvas=slot.querySelector('canvas'),r=canvas.getBoundingClientRect();
    var w=Math.min(cv.width,Math.max(1,Math.round(r.width*cv.width/Math.max(1,cv.clientWidth))));
    var h=Math.min(cv.height,Math.max(1,Math.round(r.height*cv.height/Math.max(1,cv.clientHeight))));
    if(canvas.width!==w || canvas.height!==h){canvas.width=w;canvas.height=h;}
    var bench=washerPhase(op,AS.amount)>=0;
    var end=wiringEnd(op),kinds=op.wiring?.terminations||[];
    var label=end?'Termination · '+end.name+(kinds.length?' · '+kinds[kinds.length-1]:''):bench?(op.prepOffStation?'Bench · Load washer ':'Load washer ')+(washerPhase(op,AS.amount)+1)+' / '+op.prepare.length:'Joint detail';
    if(caption.textContent!==label)caption.textContent=label;
    var box=end?[...end.at.map(v=>v-12),...end.at.map(v=>v+12)]:washerCameraBox(true) || jointFocusBox(op) || op.frame;
    drawScene(w,h,assemblyView(box,w/h,4,AS.detailAxes),true);
    var ctx=canvas.getContext('2d');ctx.drawImage(cv,0,cv.height-h,w,h,0,0,w,h);
    const phase=washerPhase(op,AS.amount),prep=op.prepArrows?.[phase];
    let routes=[];
    if(prep){
      const end=prep.at(-1);
      routes=[[addv(end,sub(prep[0],end),washerRemaining(op.prepare,phase,AS.amount)),end]];
    }else if(op.withdraw?AS.amount<.99:AS.amount>.01){
      routes=(op.arrows||[]).map(remainingArrow);
    }
    for(const route of routes){
      const points=route.map(p=>projectPoint(p,w,h));if(points.length<2||points.some(p=>!p))continue;
      const a=points.at(-2),b=points.at(-1);
      const dx=b[0]-a[0],dy=b[1]-a[1],length=Math.hypot(dx,dy),scale=w/r.width;
      if(length<3*scale)continue;
      const ux=dx/length,uy=dy/length,offset=8*scale,head=Math.min(5*scale,length*.35);
      const side=b[1]<h/2?1:-1;
      ctx.save();ctx.translate(-uy*offset*side,ux*offset*side);ctx.lineCap='round';ctx.lineJoin='round';
      ctx.beginPath();ctx.moveTo(...points[0]);points.slice(1).forEach(p=>ctx.lineTo(...p));
      ctx.moveTo(b[0]-head*ux-head*.5*uy,b[1]-head*uy+head*.5*ux);
      ctx.lineTo(b[0],b[1]);ctx.lineTo(b[0]-head*ux+head*.5*uy,b[1]-head*uy-head*.5*ux);
      ctx.strokeStyle='#fff';ctx.lineWidth=3.5*scale;ctx.stroke();
      ctx.strokeStyle='#9f3c14';ctx.lineWidth=1.5*scale;ctx.stroke();ctx.restore();
    }
  }

  function assemblyAdvance(change) {
    var n=AS.sub+change, c=AS.index, steps=DATA.assembly.story.variants[AS.key];
    if(n>=AS.step.ops.length){ if(c+1>=steps.length)return; c++; n=!AS.step.ops.length ? 0 : -1; }
    else if(n< -1){ if(!c)return; n=steps[--c].ops.length-1; }
    assemblyStep(c,false,n);
  }

  function assemblyPlay(single) {
    if (AS.playing) {
      AS.pass++; AS.playing=false; $('as-play').textContent='Resume section'; return;
    }
    if((AS.ended || AS.sub===-1) && !single) assemblyStep(AS.index,false,0);
    var reduced=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var guide=AS;
    function run() {
      if(guide!==AS || AS.op.obstruction || AS.op.accessHold)return;
      var ticket=++AS.pass, active=AS.op, start=performance.now()-(AS.elapsed||0), duration=active.prepare ? 1600+active.prepare.length*750 : (active.offset || active.poseClose) ? 1350 : 0;
      AS.playing=true; $('as-play').textContent='Pause';
      function tick(now) {
        if(guide!==AS || ticket!==AS.pass)return;
        var elapsed=AS.elapsed=now-start;
        var progress=duration ? Math.min(1,Math.max(0,(elapsed-300)/duration)) : 1;
        assemblySetAmount(!reduced && duration ? (active.withdraw ? progress : 1-progress) : Number(!!active.withdraw));
        if(active.prepare && !AS.full && !AS.manualCamera && !AS.contact && !onPrepBench()){var close=washerCameraBox();if(close)frameAssemblyBox(close);}
        dirty();
        if(elapsed<duration+(single?350:Math.max(1700,active.text.split(/\s+/).length*185))){
          requestAnimationFrame(tick);return;
        }
        AS.ended=!single; AS.playing=false; AS.elapsed=0; $('as-play').textContent=single?'Play section':'Replay section';
        if(!single && AS.sub+1<AS.step.ops.length){assemblyStep(AS.index,false,AS.sub+1);run();}
      }
      requestAnimationFrame(tick);
    }
    run();
  }

  function wsInit() {
    $('as-fit-count').onclick=function(){
      var list=$('as-fit-list'); if(!list)return;
      list.open=true; var summary=list.querySelector('summary');summary.focus();summary.scrollIntoView({block:'nearest'});
    };
    $('as-extra').addEventListener('contextmenu',function(e){var row=e.target.closest('li[data-members]');if(!row)return;e.preventDefault();listMenu(row,e.clientX,e.clientY);});
    $('as-extra').addEventListener('click',function(e){
      var partRow=e.target.closest('li[data-members]');if(partRow){asPartKey=listKey(partRow);listChoose(partRow,e,$('as-extra'));return;}          // (13 Dec: the part's panel under the 3D view, asPart)
      var pairButton=e.target.closest('[data-contact]');
      if(pairButton){
        var pair=AS.op.fitEvidence[Number(pairButton.dataset.contact)];
        if(AS.contact===pair){ assemblyStep(AS.index,false,AS.sub); return; }
        AS.contact=pair;
        AS.show=new Set([pair.moving,pair.obstacle]);
        AS.active=new Set([pair.moving]);
        AS.full=false;viewScopeLabel();
        this.querySelectorAll('[data-contact]').forEach(function(b){b.setAttribute('aria-pressed',String(b===pairButton));});
        if(pair.centre){
          TW=null;st.ortho=AS.projection ?? false;st.view='';
    cameraNav.state(st.view,st.ortho);
          cam.target=pair.centre.slice();
          cam.dist=clampDist(28/Math.tan(cam.fov/2));
        } else {fitView();}
        dirty();return;
      }
      var button=e.target.closest('[data-fit-step]');
      if(button){var pos=button.dataset.fitStep.split(',');assemblyStep(+pos[0],false,+pos[1]);}
    });
    $('as-mobile').onchange=function(){setWs(this.value);};
    $('as-pdf').addEventListener('click',function(e){          // (12 Dec) a revision's PDF still being made: it downloads by itself when ready (pdfWatch)
      if(!PDFW.url || this.getAttribute('href')!==PDFW.url || e.button!==0)return;
      if(PDFW.state==='ready')return;          // (a ready file: the native download, at once)
      if(e.metaKey || e.ctrlKey || e.shiftKey){pdfOpened();return;}          // (a click that opens a tab or a window: the browser's own, on the waiting page, which downloads it)
      e.preventDefault();PDFW.want=true;pdfShow(this);pdfAsk(true,PDFW.state==='failed');          // (a plain click, or Option-click, the browser's download: its progress here)
    });
    $('as-pdf').addEventListener('auxclick',function(e){if(e.button===1 && PDFW.url && this.getAttribute('href')===PDFW.url)pdfOpened();});          // (a middle click: a new tab, as Cmd-click)

    $('as-prev').onclick = function () { assemblyAdvance(-1); };
    $('as-next').onclick = function () { assemblyAdvance(1); };
    $('as-step').onchange = function (e) { assemblyStep(+e.target.value,false,-1); };
    $('as-sub').onchange = function (e) { assemblyStep(AS.index,false,+e.target.value); };
    $('as-play').onclick = function(){assemblyPlay(false);};
    $('as-once').onclick = function(){
      AS.pass++; AS.playing=false; AS.ended=false; AS.elapsed=0;
      assemblyPlay(true);
    };
    window.addEventListener('hashchange',function(){
      var target=new URLSearchParams(location.hash.slice(1));
      const asked=target.get('ws'),old=asked==='bom' || asked==='shop' || asked==='make',workspace=old?'manufacturing':asked==='drafter'?'design':asked;          // (12 Dec: an old BOM link: All components; 14 Dec: an old Drawings link: Design)
      if(!WSD[workspace])return;
      if(target.has('kit')&&target.get('kit')!==KIT)setKit(target.get('kit'));
      if(target.has('rear')&&target.get('rear')!==REAR)setRear(target.get('rear'));
      const different=WS!==workspace;
      if(different || old)setWs(old?'bom':workspace);
      inspectFitPair(target);
      if(PROJECT && workspace==='analysis' && (['check','calc','load','case'].some(k=>target.has(k)) || (target.has('study') && $('project-analysis-case')?.value!=='study-'+target.get('study'))))openProjectAnalysis(true);
      if(workspace==='assembly' && DATA.assembly?.story)assemblyLink(target.get('chapter'),target.get('step'),target.get('sub'),target.get('fromPublished'));
    });
    $('as-explode').onclick = function(){
      AS.pass++; AS.playing=false; AS.elapsed=0; AS.ended=false; assemblySetAmount(AS.amount>0?0:1);
      if(AS.op.prepare && !AS.full && !AS.manualCamera)assemblyCamera();
      $('as-play').textContent='Play section'; this.textContent=AS.amount?'Seated position':'Start position'; this.setAttribute('aria-pressed',String(!!AS.amount));dirty();
    };
    $('as-full').onclick=function(){AS.full=!AS.full;viewScopeLabel();assemblyCamera();dirty();};
    if (PROJECT)setupProjectWorkspace();
    else if (!DATA.assembly) $('rail').querySelector('[data-ws="assembly"]').hidden = true;
    placePanel(); if (DESK.addEventListener) DESK.addEventListener('change', function () { placePanel(); select(SELP,false,true,selectedParts); });
    var w = 'design'; if(!PROJECT)try { w = localStorage.getItem(WS_KEY) || 'design'; } catch (e) { /* no storage */ } if (HASH.ws) w = HASH.ws; if (w === 'drafter') w = 'design';          // (14 Dec: no Drawings workspace: an old link opens Design)
    if (w === 'bom' || w === 'shop' || w === 'make') mfgOpenAll = true;          // (12 Dec: the BOM is Manufacturing's All components)
    w = { loads: 'analysis', stress: 'analysis', shop: 'manufacturing', make: 'manufacturing', bom: 'manufacturing' }[w] || w;
    if (w === 'assembly' && !DATA.assembly && !PROJECT) w = 'design';          // (5 Dec: LOADS + STRESS are ANALYSIS, PARTS & SHOP + MAKE are BOM)
    if(DATA.assembly?.reviewSnapshot){
      w='assembly';
      const snapshot=DATA.assembly.reviewSnapshot;
      document.body.classList.add('assembly-snapshot');
      const back=document.querySelector('header .projects-menu');
      back.textContent='Back to BOM';back.href=snapshot.back;
      const title=document.querySelector('header h1');
      title.textContent=snapshot.title;title.title=DATA.assembly.design;
      document.body.dataset.pm='3d';
      $('as-mobile').hidden=true;
    }else if(DATA.assembly && DATA.assembly.projectRevision){
      if(!HASH.ws)w='assembly';
      document.body.classList.add('draft-guide');
      $('as-mobile').querySelector('[value=bom]')?.remove();
      var rev=DATA.assembly.projectRevision,back=document.querySelector('header h1');
      if(back){          // (round 2) the title leads back to this revision on the board's timeline (where the retired CAD history page was)
        const to=document.createElement('a');to.textContent=(DATA.assembly.archivedPublished?'Published assembly · r':'Working assembly · r')+rev;
        to.href='/p/folding-board/#'+new URLSearchParams({ws:'design',timeline:'project',trev:rev});to.title='Revision '+rev+' on the board\'s timeline: who changed what, when; restore it';
        back.replaceChildren(to);
      }
      var note=document.createElement('p');note.className='aw-fit';
      note.textContent=(DATA.assembly.archivedPublished?'Published assembly revision '+rev+'.':'Working revision '+rev+'. Changed fits need review.')+(DATA.assembly.unassigned.length?' Components awaiting a step: '+DATA.assembly.unassigned.join(', ')+'.':'');
      $('ws-assembly').querySelector('.aw-work').prepend(note);
    }
    setWs(WSD[w] ? w : 'design');
    inspectFitPair(new URLSearchParams(location.hash.slice(1)));
    [['tree', '--tw', 220, 560, 'right'], ['side', '--sw', 280, 1200, 'left']].forEach(function (q) {          // (5 Dec) each side panel's width: drag its inner edge; remembered; a double click resets it
      var el = $(q[0]), h = document.createElement('div'); h.className = 'rsz ' + q[4]; h.title = 'Drag: width · double-click: reset'; el.appendChild(h);
      // (13 Dec: Manufacturing's table is in the COMPONENTS dock under the 3D view: its panel has the one width of every workspace's, no width of its own)
      function at() { return [q[1], q[3], 'folding-board-w-' + q[0]]; }
      function set(w, a) { a = a || at(); if (w) el.style.setProperty(a[0], Math.round(Math.max(q[2], Math.min(a[1], w))) + 'px'); else el.style.removeProperty(a[0]); window.dispatchEvent(new Event('resize')); dirty(); }
      try { var v = +localStorage.getItem('folding-board-w-' + q[0]); if (v) set(v, [q[1], q[3]]); } catch (e) { /* no storage: the default */ }
      h.addEventListener('pointerdown', function (e) {
        e.preventDefault(); e.stopPropagation(); var r = el.getBoundingClientRect(), a = at(); h.classList.add('on');
        // (12 Dec, the checker: Manufacturing's edge dragged to 760 px squeezed Activity and Chat) the left panel takes its room from the 3D view only,
        // down to the view's minimum: Activity and Chat keep the width they have. Where the window is too narrow for the three (both panels then shrink
        // together, CSS flex), the width written is the one that draws the panel's edge where the pointer is
        var fit = function (w) { return w; };
        if (q[0] === 'tree') {
          var side = $('side'), view = $('view'), s0 = side.getClientRects().length ? side.getBoundingClientRect().width : 0, v = view.getBoundingClientRect().width;
          var V = parseFloat(getComputedStyle(view).minWidth) || 0, W = r.width + v + s0, max = r.width + Math.max(0, v - V);
          var S = side.classList.contains('folded') || !s0 ? 0 : parseFloat(side.style.getPropertyValue('--sw')) || 384;          // (its own width: --sw, else the 384 px of .side; folded, it never shrinks)
          fit = function (w) { w = Math.min(max, w); return S && w + S + V > W ? w * S / Math.max(1, W - V - w) : w; };
        }
        function mv(ev) { set(fit(q[4] === 'right' ? ev.clientX - r.left : r.right - ev.clientX), a); }
        function up() { window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up); h.classList.remove('on'); try { localStorage.setItem(a[2], String(Math.round(el.getBoundingClientRect().width))); } catch (e2) { /* this visit only */ } }
        window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
      });
      h.addEventListener('dblclick', function (e) { e.stopPropagation(); var a = at(); set(0, a); try { localStorage.removeItem(a[2]); } catch (e2) { /* nothing kept */ } });
      h.addEventListener('click', function (e) { e.stopPropagation(); });
    });
    $('rail').addEventListener('click', function (e) { var b = e.target.closest('[data-ws]'); if (!b) return; var w2 = b.getAttribute('data-ws'); if (w2 === WS && !$('tree').classList.contains('folded')) setTree(false, true); else setWs(w2); });
  }
  function casesHTML() {                                             // (until study/loads_export.py has run: the load cases' names)
    var n = []; ['front', 'rear', 'plain'].forEach(function (k) { ((R.runs[k] || {}).caseNames || []).forEach(function (c) { if (n.indexOf(c) < 0) n.push(c); }); });
    return '<ol class="cfl">' + n.map(function (c) { return '<li>' + esc(c) + '</li>'; }).join('') + '</ol>';
  }
  // ---------------- (12 Dec) the BOM is Manufacturing's All components:
  // every component, made or bought, in one table (mfg-table.js) grouped by section, method or region, its price, subtotals and the unit total; each
  // method lists its own components in the same table; made parts' files (the board's v10/ORDER files, a project's drawings), bought parts' shops.
  // The rows come from here (bomRows: the Browser's sections and families, the board's order lines); a click on a row: that part, as in every list ----------------
  function bomSrc(p) { var i = R.pi[p.id] || {}; return KIT === 'public' && i.p !== undefined ? { key: 'p' + i.p, line: R.plines[i.p] } : i.m ? { key: 'm' + i.m, mk: i.m, made: R.made[i.m] } : i.l !== undefined ? { key: 'l' + i.l, line: R.lines[i.l] } : null; }
  function orderURL(m, f) {
    const prefix=R.orderPrefix ? R.orderPrefix.split('/') : [];
    const path=[...prefix,m.folder,...f.split('/')].map(encodeURIComponent).join('/');          // (10 Dec: a public-kit-only file sits in its folder's 'public kit only' subfolder)
    return (/^https?:$/.test(location.protocol) ? '/order/' : 'ORDER/') + path;
  }
  let printGeneration=0,printPanel=null,printView=null;
  const printParts=new Set();
  let printScope=false;
  let lastPrint=null;
  // (12 Dec) the table's code (mfg-table.js, inlined in this page: the page opened from a file draws its BOM too), workshop.js, the BOM's model (rows,
  // prices, one currency; built once per kit, rear plates and revision), what the plan and the methods said, the view shown ('all': the BOM; 'method'),
  // and whether Manufacturing opens on All components (an old BOM link, a BOM task)
  let MT=window.MfgTable || null,SHOP=null,bomModel=null,bomModelPromise=null,bomModelKey='',bomGen=0,mfgState=null,mfgMethods=[],mfgView='',mfgOpenAll=false;
  const mfgModule=()=>MT?Promise.resolve(MT):Promise.reject(Error('Reload the page: its bill of materials did not load.'));
  const mfgOnline=()=>/^https?:$/.test(location.protocol);          // (the page opened from a file: no statuses, suppliers, quotes or Excel file)
  function closeManufacturing(){
    printGeneration++;
    printPanel?.close();printPanel=null;closeViewMenu(false);
  }
  const mfgEnd=()=>$('mfg-dock').querySelector('[data-mfg=end]');
  const mfgNote=text=>Object.assign(document.createElement('p'),{className:'shop-mini mfg-note',textContent:text});
  // (13 Dec) the dock's title: COMPONENTS,
  // with the chosen method's name when it is not All components
  function dockTitle(name){$('print-title').textContent=name?'Components · '+name:'Components';}
  // the chosen card's count: the rows its list shows
  function shownCount(n){MT?.methodCount($('ws-manufacturing').querySelector('[data-shop=methods]'),$('manufacturing-panel').dataset.method || 'all',n);}
  // (12 Dec, the checker: a row of check_ux_selection's list was clicked while the list was drawn again) All components as last drawn: its model, its
  // grouping and its table. Manufacturing mounted again (back from another workspace) with the same model and grouping keeps that table: the rows under
  // the pointer are never replaced by the same rows, so a click on them is never lost and the scroll stays
  let drawnBom={model:null,group:'',table:null},drawnMethod=null;          // (drawnMethod: a method's list as last drawn, {ids, describe, name}: grouped again from it)
  // while the panel mounts: the list it opens on, never another (12 Dec, the checker: the board drew its 3D-printed parts, then All components 0.2 s
  // later, and a click on the first list chose a part that was gone)
  function mfgLoading(all){
    mfgView='';drawnMethod=null;
    const list=$('print-parts');
    mfgEnd().hidden=true;list.classList.remove('pg-bom');
    if(all)dockTitle('');
    list.replaceChildren(mfgNote('Loading components…'));delete list.dataset.empty;
    overview();
  }
  function lightParts(ids){          // (10 Dec, layout: once a method lists its components the view is in X-ray, those lit, even when there are none)
    printParts.clear();printScope=true;
    for(const id of ids){const p=byId[id];if(p && !offVariant(p))printParts.add(id);}
    dirty();
  }
  // (11 Dec) a method's components, (12 Dec) in the BOM's table, one row per CAD instance (each is printed, cut or quoted on its own): describe(toolsCell,
  // id, button) adds its details and tools (workshop.js), its chip goes in its Status cell; its source and prices come from the BOM's model
  function showPrintParts(ids,describe,name){
    mfgView='method';drawnMethod={ids,describe,name};
    const list=$('print-parts'),end=mfgEnd(),kept=[];
    end.hidden=true;end.replaceChildren();list.classList.remove('pg-bom');          // (the folded status line is All components' only)
    for(const id of ids){const p=byId[id];if(p && !offVariant(p) && !kept.includes(id))kept.push(id);}
    lightParts(kept);
    dockTitle(name);
    list.replaceChildren();
    if(kept.length && MT){
      const plan=new Map((mfgState?.rows || []).map(r=>[r.id,r]));          // (13 Dec: grouped as the sliders say, once the model knows each row's section, method and region)
      MT.renderTable(list,kept.map(id=>MT.instanceRow(bomModel,id,labelOf(byId[id]),plan.get(id)?.qty)),bomModel,{tools:true,describe:!!describe,footLabel:'Subtotal',label:name,status:mfgOnline(),group:bomModel?MT.groupBy():null});
      for(const tr of list.querySelectorAll('tr.mfg-row')){const b=tr.querySelector('button[data-members]');describe?.(tr.querySelector('.mfg-tools'),b.dataset.part,b);}
    }
    list.dataset.empty=String(!kept.length);
    shownCount(kept.length);
    syncLists(false);mfgFind();statusFilter();overview();
  }
  function refillMethod(){          // the model came after a method's rows: their source and prices (grouped: the list drawn again, in its groups)
    const list=$('print-parts');if(mfgView!=='method' || !MT || !bomModel || !list.querySelector('table.mfg-table'))return;
    if(drawnMethod && MT.groupBy()!=='none' && !list.querySelector('tbody[data-group]')){showPrintParts(drawnMethod.ids,drawnMethod.describe,drawnMethod.name);return;}          // (20 Dec: no groups by default: the rows filled in place)
    const plan=new Map((mfgState?.rows || []).map(r=>[r.id,r]));
    list.dataset.currency=bomModel.currency;
    for(const tr of list.querySelectorAll('tr.mfg-row')){const b=tr.querySelector('button[data-members]');if(b)MT.fill(tr,MT.instanceRow(bomModel,b.dataset.part,labelOf(byId[b.dataset.part]),plan.get(b.dataset.part)?.qty),bomModel.currency);}
    const note=list.querySelector('.mfg-cur');if(note)note.textContent=bomModel.converted?bomModel.note:'';
    MT.totals(list);mfgFind();statusFilter();overview();
  }
  // a click anywhere on a row chooses its parts (its name is the row's button, the keyboard's stop); its links, chip and tool do their own
  function mfgRowButton(e){
    if(e.target.closest('a,input,select,summary,.pg-status,.mfg-tools,.mfg-files'))return null;
    return e.target.closest('button[data-members]') || e.target.closest('tr.mfg-row')?.querySelector('button[data-members]') || null;
  }
  $('print-parts').addEventListener('click',e=>{const b=mfgRowButton(e);if(b)listChoose(b,e,$('print-parts'));});
  // (14 Dec) checkboxes to select more than one component: a row's box adds or removes its parts; the header's, all of them
  $('print-parts').addEventListener('change',e=>{
    const box=e.target.closest('input.mfg-check');if(!box)return;
    if(box.classList.contains('mfg-check-all')){const all=[...$('print-parts').querySelectorAll('tbody button[data-members]')].flatMap(membersOf);chooseParts(box.checked?all:[],'replace');return;}
    const row=box.closest('tr.mfg-row')?.querySelector('button[data-members]');if(row)chooseParts(membersOf(row),'toggle',{anchor:listKey(row)});
  });
  $('print-parts').addEventListener('contextmenu',e=>{const b=mfgRowButton(e);if(!b)return;e.preventDefault();listMenu(b,e.clientX,e.clientY);});
  function mfgFind(){const list=$('print-parts');if(MT && list.querySelector('table.mfg-table'))MT.filter(list,QTEXT,QF?new Set([...QF].map(p=>p.id)):null);}
  // ---------------- (13 Dec) the COMPONENTS dock: over the 3D view's bottom on a desk, with the electronics dock's
  // edge and title row (wiring.css .ew-sash, .ew-dh: either drags its height; a double click on the edge resets it), its height kept on this device,
  // all the way down its title line only; the 3D view framed in what it leaves free (BoardViewer.cover: the 3D model lifted so it centres on
  // what is left of the 3D viewer). On a phone or a tablet a block of the panel, after the overview ----------------
  const DOCK_KEY='folding-board-mfg-dock-2',DOCK_DEFAULT=.25,DOCK_MQ=window.matchMedia('(max-width:820px)');          // (14 Dec: the 3D area the top 3/4, the components the bottom 1/4; a new key: the old remembered height gives way once)
  let dockFrac=(()=>{try{const v=+localStorage.getItem(DOCK_KEY);return v>0 && v<=1?v:null;}catch(e){return null;}})(),mfgAutoCam=null;
  const dockOnDesk=()=>$('mfg-dock').parentNode===$('view');
  function placeDock(){
    const d=$('mfg-dock');
    if(DOCK_MQ.matches){const p=$('manufacturing-panel');if(p.nextElementSibling!==d)p.after(d);}
    else if(d.parentNode!==$('view'))$('view').append(d);
    applyDock();
  }
  function dockFree(){const vt=$('vt'),h=vt && vt.offsetHeight;return Math.max(150,h?h+12+24:0);}          // (the 3D view's tool column stays whole above it, as above the electronics dock)
  function dockLimits(){const vh=Math.max(1,$('view').clientHeight),head=$('print-summary').offsetHeight || 41;return [head,Math.max(head,vh-dockFree())];}
  function applyDock(px){
    const d=$('mfg-dock'),v=$('view');
    if(!dockOnDesk()){v.style.removeProperty('--mfg-h');d.classList.remove('folded');if(WS==='manufacturing')setCover({top:0,bottom:0});return;}
    if(WS!=='manufacturing' || v.clientHeight<2)return;          // (another workspace, the view hidden: its height and cover stay as they are)
    const lim=dockLimits(),h=Math.round(Math.max(lim[0],Math.min(lim[1],px!=null?px:(dockFrac ?? DOCK_DEFAULT)*v.clientHeight)));
    v.style.setProperty('--mfg-h',h+'px');d.classList.toggle('folded',h<=lim[0]+1);
    const s=d.querySelector('.ew-sash');s.setAttribute('aria-valuenow',String(h));s.setAttribute('aria-valuemin',String(Math.round(lim[0])));s.setAttribute('aria-valuemax',String(Math.round(lim[1])));
    setCover({top:0,bottom:h});
  }
  function dockHeight(px,keep){
    const lim=dockLimits(),h=Math.round(Math.max(lim[0],Math.min(lim[1],px)));
    if(keep){dockFrac=h/Math.max(1,$('view').clientHeight);try{localStorage.setItem(DOCK_KEY,String(dockFrac));}catch(e){/* this visit only */}}
    applyDock(h);
  }
  function dockReset(){dockFrac=null;try{localStorage.removeItem(DOCK_KEY);}catch(e){/* nothing kept */}applyDock();dockRefit();}
  const sameCam=(a,b)=>!!a && !!b && Math.abs(Math.sin(a.yaw-b.yaw))<1e-6 && Math.abs(a.pitch-b.pitch)<1e-6 && Math.abs(a.dist/b.dist-1)<1e-6 && a.target.every((x,i)=>Math.abs(x-b.target[i])<1e-6);
  function dockRefit(){          // (the whole board framed again in the room left, unless the camera was moved since it was framed)
    if(WS!=='manufacturing' || !sameCam(TW?TW.b:camNow(),mfgAutoCam))return;
    flyTo(null,null,null,null,null);mfgAutoCam=TW?TW.b:camNow();
  }
  function dockDrag(e){          // the edge or the title row (not its buttons): the dock's height follows the pointer
    if(e.button!==0 || !dockOnDesk() || e.target.closest('button,a,select,input'))return;
    const id=e.pointerId,h0=$('mfg-dock').getBoundingClientRect().height,y0=e.clientY;let moved=false;
    const mv=ev=>{if(ev.pointerId!==id)return;const dy=ev.clientY-y0;if(!moved && Math.abs(dy)<3)return;moved=true;document.body.classList.add('ew-resizing');dockHeight(h0-dy,false);};
    const up=ev=>{
      if(ev.pointerId!==id)return;
      window.removeEventListener('pointermove',mv,true);window.removeEventListener('pointerup',up,true);window.removeEventListener('pointercancel',up,true);
      document.body.classList.remove('ew-resizing');
      if(moved){dockHeight(h0-(ev.clientY-y0),true);requestAnimationFrame(dockRefit);}          // (where the pointer is let go: a last move the browser merged still counts)
    };
    window.addEventListener('pointermove',mv,true);window.addEventListener('pointerup',up,true);window.addEventListener('pointercancel',up,true);
    e.preventDefault();
  }
  {
    const d=$('mfg-dock'),s=d.querySelector('.ew-sash');
    s.addEventListener('pointerdown',dockDrag);d.querySelector('.ew-dh').addEventListener('pointerdown',dockDrag);
    s.addEventListener('dblclick',dockReset);
    s.addEventListener('keydown',e=>{
      const grow={ArrowUp:1,ArrowDown:-1}[e.key];
      if(grow){dockHeight(d.getBoundingClientRect().height+grow*24,true);dockRefit();}else if(e.key==='Home')dockReset();else return;
      e.preventDefault();
    });
    DOCK_MQ.addEventListener('change',()=>{if(WS==='manufacturing')placeDock();});
    new ResizeObserver(()=>{if(WS==='manufacturing')applyDock();}).observe($('view'));
  }
  // ---------------- (13 Dec) the sliders at the right of the dock's title: a small menu, Group by and Status, two dropdowns that change the list at once ----------------
  const viewMenu=$('mfg-viewmenu'),groupSel=$('mfg-group'),statusSel=$('mfg-status');
  document.body.append(viewMenu);          // (fixed beside its button, over the page: never cut off by the dock or the panel)
  let mfgStatus='',viewOff=null;
  function placeViewMenu(){
    const b=$('mfg-view').getBoundingClientRect(),m=viewMenu.getBoundingClientRect(),pad=8;
    let top=b.bottom+4;if(top+m.height>innerHeight-pad)top=Math.max(pad,b.top-4-m.height);
    viewMenu.style.left=Math.max(pad,Math.min(b.right-m.width,innerWidth-pad-m.width))+'px';viewMenu.style.top=top+'px';
  }
  function openViewMenu(){
    groupSel.value=MT?MT.groupBy():'none';statusSel.value=mfgStatus;
    $('mfg-status-field').hidden=!mfgOnline();          // (the page opened from a file has no statuses)
    viewMenu.hidden=false;$('mfg-view').setAttribute('aria-expanded','true');placeViewMenu();
    viewOff=new AbortController();const o={capture:true,signal:viewOff.signal};
    document.addEventListener('pointerdown',e=>{if(!viewMenu.contains(e.target) && !$('mfg-view').contains(e.target))closeViewMenu(false);},o);
    document.addEventListener('keydown',e=>{if(e.key==='Escape' && !viewMenu.hidden){e.preventDefault();e.stopPropagation();closeViewMenu(true);}},o);
    window.addEventListener('resize',placeViewMenu,o);
    groupSel.focus({preventScroll:true});
  }
  function closeViewMenu(focus){
    if(viewMenu.hidden)return;
    viewMenu.hidden=true;$('mfg-view').setAttribute('aria-expanded','false');viewOff?.abort();viewOff=null;
    if(focus)$('mfg-view').focus({preventScroll:true});
  }
  $('mfg-view').addEventListener('click',()=>viewMenu.hidden?openViewMenu():closeViewMenu(true));
  groupSel.addEventListener('change',()=>{          // (kept on this device, as the grouping was)
    MT?.keepGroup(groupSel.value);
    if(mfgView==='all' && drawnBom.model)renderBom(drawnBom.model);
    else if(mfgView==='method' && drawnMethod)showPrintParts(drawnMethod.ids,drawnMethod.describe,drawnMethod.name);
  });
  statusSel.addEventListener('change',()=>{mfgStatus=statusSel.value;statusFilter();});
  // the status a row shows (its chip) against the one chosen: the others are hidden, and the subtotals and the foot count the rows shown
  function statusFilter(){
    const list=$('print-parts');
    for(const tr of list.querySelectorAll('tr.mfg-row'))tr.classList.toggle('pg-out',!!mfgStatus && tr.querySelector('.pg-status')?.dataset.status!==mfgStatus);
    if(MT && list.querySelector('table.mfg-table'))MT.totals(list);
  }
  document.addEventListener('pg-change',()=>{if(WS==='manufacturing'){statusFilter();overview();}});          // (a chip drawn or changed: component-progress.js)
  // (13 Dec) the workbook the Excel link downloaded: a plain link the browser follows from the click,
  // ready once the page has kept the rows it shows (bom_data.py); the page opened from a file has none
  const xlsxReady=new Map();          // kit -> true, else why not
  function xlsxLink(){
    const a=$('mfg-xlsx'),ready=xlsxReady.get(KIT);
    a.hidden=!mfgOnline();
    if(ready===true){a.href=PROJECT_PATH+'manufacturing/bom.xlsx?'+new URLSearchParams({kit:KIT});a.setAttribute('download','');a.removeAttribute('aria-disabled');a.title=a.getAttribute('aria-label');}
    else{a.removeAttribute('href');a.removeAttribute('download');a.setAttribute('aria-disabled','true');a.title=ready || 'Preparing the bill of materials…';}
  }
  $('mfg-xlsx').addEventListener('click',e=>{if(e.currentTarget.getAttribute('aria-disabled')==='true')e.preventDefault();});
  document.addEventListener('bom-workbook',e=>{xlsxReady.set(e.detail.kit,e.detail.ready?true:e.detail.error || 'The bill of materials could not be prepared.');xlsxLink();});
  // ---------------- (13 Dec) the chosen method's overview, in as few words as possible: what one unit costs (its list's total, every row), when its
  // suppliers deliver (their own words in the catalog: mfg-table.js delivery; none known: two words), and how many of its lines are still needed
  // (their status), when some are ----------------
  function overview(){
    const box=$('ws-manufacturing').querySelector('[data-mfg=overview]'),list=$('print-parts'),t=list.mfgTotals;
    if(!box)return;
    if(!MT || !mfgView || !list.querySelector('table.mfg-table') || !t){box.replaceChildren();return;}
    const line=(k,label,value,note)=>{const d=document.createElement('div'),dt=document.createElement('dt'),dd=document.createElement('dd'),b=document.createElement('b');
      d.dataset.k=k;dt.textContent=label;b.textContent=value;dd.append(b);if(note)dd.append(Object.assign(document.createElement('small'),{textContent:note}));d.append(dt,dd);return d;};
    const out=[line('cost','Cost',t.none?'No prices yet':MT.money(t.all,list.dataset.currency || 'EUR'),t.none?'':'one unit')];
    const rows=mfgView==='all'?(drawnBom.model?.rows || []):[...new Set([...list.querySelectorAll('tr.mfg-row button[data-members]')].map(b=>bomModel?.byId.get(b.dataset.part)).filter(Boolean))];
    const d=MT.delivery(rows);
    if(d.any)out.push(line('delivery','Delivery',d.most==null?'Not known':d.unknown?d.most+'+ days':'about '+d.most+(d.most===1?' day':' days')));
    const chips=[...list.querySelectorAll('tr.mfg-row .pg-status')],needed=chips.filter(c=>c.dataset.status==='needed').length;
    if(needed)out.push(line('needed','Needed',String(needed),'of '+list.querySelectorAll('tr.mfg-row').length));
    box.replaceChildren(...out);
  }
  // the BOM's model (mfg-table.js buildModel): the page's rows, Manufacturing's plan and methods, the server's suppliers, regions, prices and currency
  const bomKey=()=>[KIT,REAR,mfgState?.revision ?? '',PROJECT?.revision ?? ''].join('/');
  function ensureBomModel(){
    const key=bomKey();
    if(bomModelPromise && bomModelKey===key)return bomModelPromise;
    bomModelKey=key;bomModel=null;const gen=++bomGen;
    bomModelPromise=mfgModule().then(T=>mfgOnline()?T.buildModel({base:PROJECT_PATH+'manufacturing/',query:{kit:KIT,rear:REAR,rev:mfgState?.revision},rows:bomRows(),state:mfgState,methods:mfgMethods})
        :T.fileModel({rows:bomRows(),state:null,methods:[]}))          // (a file: the page's own rows and prices, in euros at the rates written into the page)
      .then(m=>{if(gen!==bomGen)return bomModelPromise;bomModel=m;refillMethod();keepBomWorkbook(m);printPanel?.counts?.();return m;});          // (13 Dec: All components' card counts its lines)
    return bomModelPromise;
  }
  function resetBomModel(){bomModelPromise=null;bomModelKey='';bomGen++;}
  document.addEventListener('supplier-choice-saved',()=>{resetBomModel();if(WS==='manufacturing')ensureBomModel();});          // (a method's supplier: its rows' Source)
  // the rows the table shows, kept by the server for the Excel link (a plain link: the browser downloads from the click itself)
  function keepBomWorkbook(m){
    if(!/^https?:$/.test(location.protocol) || !MT)return;
    const body=MT.workbookModel(m,m.rows,{title:PROJECT?.name || (document.querySelector('header h1')?.textContent || '').replace(/\s+/g,' ').trim() || 'Folding Board',
      revision:mfgState?.revision ?? PROJECT?.revision,kit:PROJECT?'':KIT==='public'?'Public kit':'Personal kit',destination:SHOP && m.destination?.country?SHOP.destinationText(m.destination):''});
    const kit=KIT;
    MT.keepWorkbook(PROJECT_PATH+'manufacturing/',kit,body,bomToken)
      .then(()=>document.dispatchEvent(new CustomEvent('bom-workbook',{detail:{kit,ready:true}})))
      .catch(e=>document.dispatchEvent(new CustomEvent('bom-workbook',{detail:{kit,error:e.message}})));
  }
  // All components: the bill of materials, in the dock; below the table the automatic status items (folded) with the resolved records, a project's
  // wires to cut
  async function showBom(generation){
    mfgView='all';drawnMethod=null;
    const list=$('print-parts');
    dockTitle('');
    if(!bomModel){          // (never the totals of another kit or revision over it)
      mfgEnd().hidden=true;
      list.replaceChildren(mfgNote('Loading components…'));delete list.dataset.empty;overview();
    }
    let model;
    try{model=await ensureBomModel();}
    catch(e){if(generation===printGeneration && mfgView==='all')list.replaceChildren(Object.assign(document.createElement('p'),{className:'shop-warning',textContent:e.message}));return;}
    if(generation!==printGeneration || mfgView!=='all')return;
    if(model===drawnBom.model && MT.groupBy()===drawnBom.group && drawnBom.table?.isConnected && list.contains(drawnBom.table)){          // (drawn as it is: kept)
      lightParts(model.rows.filter(r=>r.made).flatMap(r=>r.ids));shownCount(model.rows.length);mfgEnd().hidden=false;syncLists(false);mfgFind();statusFilter();overview();return;
    }
    renderBom(model);
  }
  function renderBom(model){
    const list=$('print-parts'),end=mfgEnd(),rows=model.rows,group=MT.groupBy();
    dockTitle('');
    lightParts(rows.filter(r=>r.made).flatMap(r=>r.ids));          // (10 Dec, layout: every made component lit, the bought ones in X-ray with the rest)
    let table=null;
    if(rows.length)table=MT.renderTable(list,rows,model,{group,footLabel:'Total · one unit',label:'All components',onPlan:openCutPlan,status:mfgOnline()});
    else list.replaceChildren(mfgNote(parts.length?'No component to make or buy.':'Save the first CAD component to plan manufacturing.'));
    drawnBom={model,group,table};
    list.dataset.empty='false';          // (the X-ray note is a method's)
    shownCount(rows.length);
    bomEnd(end);bomStatus();syncLists(true);mfgFind();statusFilter();overview();
  }
  async function openManufacturing(){
    closeManufacturing();
    const generation=printGeneration, host=$('ws-manufacturing');
    const root=host.querySelector('[data-shop=workspace]'),error=host.querySelector('[data-shop=error]');
    const previous=lastPrint?.kit===KIT ? lastPrint : null;
    const notice=host.querySelector('[data-shop=notice]');error.hidden=true;notice.hidden=true;
    const localParts=()=>parts.filter(p=>p.additive || /3[- ]?D[- ]?print/i.test(R.made[R.pi[p.id]?.m]?.proc || '')).map(p=>p.id);
    xlsxLink();
    if(location.protocol==='file:'){          // (12 Dec) the page opened from a file (build8.py's one offline file): All components from the page's own rows, its one card
      root.replaceChildren();
      MT?.methodCards(host.querySelector('[data-shop=methods]'),[{key:'all',name:'All components'}],'all',()=>{});
      $('manufacturing-panel').dataset.method='all';
      mfgOpenAll=false;showBom(generation);return;
    }
    if(!progressModule)loadProgress().catch(()=>{});          // (the statuses' module, ready before the table is drawn)
    const openOn=mfgOpenAll?'all':'';mfgOpenAll=false;          // (an old BOM link or a BOM task: All components, whichever method was open)
    // (12 Dec, the checker) while the panel mounts, the list is the one it opens on: All components as drawn (the new panel keeps it when nothing
    // changed), else 'Loading components…'; 3D printing's parts at once only when it opens on 3D printing (the method it had open on this page)
    const opening=openOn || SHOP?.openedMethod?.(PROJECT_ID) || (PROJECT?'':'all');
    if(opening==='printing')showPrintParts(previous ? previous.ids : localParts(),null,'3D printing');
    else if(!(opening==='all' && mfgView==='all' && bomModel && bomModelKey===bomKey() && drawnBom.table?.isConnected))mfgLoading(opening==='all');
    // Keep a known plan readable while its current controls are revalidated on the server.
    root.inert=true;root.setAttribute('aria-busy','true');
    root.replaceChildren();          // (13 Dec: who makes the method sits under its card now: workshop.js makers)
    try{
      const meta=document.querySelector('[name=project-token]');
      const token=meta?meta.content:async ()=>{
        const response=await fetch(PROJECT_PATH+'questions');
        if(!response.ok)throw Error('Open the paired project to change its print plan.');
        return (await response.json()).token;
      };
      const [shop]=await Promise.all([import('/project-assets/workshop.js'),mfgModule()]);
      if(generation!==printGeneration)return;
      SHOP=shop;
      const revision=PROJECT?.revision ?? DATA.assembly?.projectRevision ?? lastPrint?.revision;
      const release=revision==null ? {design:R.design,signature:DATA.assembly?.cadSignature || ''} : null;
      // (13 Dec) configuration is chosen on the Design page alone and affects every other page: the kit and rear plates are the Design page's:
      // Manufacturing has no copy of them
      printPanel=shop.mountWorkshop(host,{
        project:PROJECT_ID,mode:'printing',token,revision,release,resolveRevision:workspaceRevision,kit:KIT,rear:REAR,method:openOn,          // (13 Dec: the kit and the rear plates chosen on the Design page)
        onWorkspace:setWs,
        onBom:()=>{if(generation===printGeneration)showBom(generation);},
        onComponents:(ids,name,describe)=>{
          if(generation!==printGeneration)return;
          showPrintParts(ids,describe,name);
        },
        // each card's count: the rows its list shows (All components: its lines, once its model is there; a method: its components shown)
        countOf:(key,ids)=>key==='all'?(bomModel?bomModel.rows.length:null):ids?new Set(ids.filter(id=>byId[id] && !offVariant(byId[id]))).size:null,
        onState:(d,methods)=>{
          if(generation!==printGeneration)return;
          const ids=d.rows.filter(shop.isPrintPart).map(r=>r.id);
          lastPrint={kit:KIT,revision:d.revision,ids};
          mfgState=d;if(methods)mfgMethods=methods;ensureBomModel();          // (the list: the panel draws its method's at once after this, All components' or a method's)
          notice.hidden=true;root.inert=false;root.setAttribute('aria-busy','false');
        }
      });
      await printPanel.ready;
    }catch(e){
      if(generation!==printGeneration)return;
      notice.hidden=true;root.inert=false;root.setAttribute('aria-busy','false');root.replaceChildren();error.hidden=false;error.textContent=e.message;
      const retry=document.createElement('button');retry.type='button';retry.className='btn';retry.textContent='Retry';retry.onclick=openManufacturing;root.append(retry);
    }
  }
  async function workspaceRevision(){
    if(PROJECT)return PROJECT.revision;
    if(DATA.assembly?.projectRevision)return DATA.assembly.projectRevision;
    const r=await fetch('/p/folding-board/history/timeline?'+new URLSearchParams({design:R.design,signature:DATA.assembly?.cadSignature||''}));
    if(!r.ok)throw Error('Open the live project to load the CAD revision.');
    return (await r.json()).revision;
  }
  let issueRequest=0;
  async function activityNeeds(box=document.getElementById('activity-needs')){
    if(!box||box.dataset.request||location.protocol==='file:')return;
    const request=String(++issueRequest);
    box.dataset.request=request;
    const current=()=>box.isConnected && box.dataset.request===request;
    try{
      const q=new URLSearchParams({kit:KIT,rear:REAR}),rev=await workspaceRevision();if(!current())return;if(rev!=null)q.set('rev',rev);
      const r=await fetch(PROJECT_PATH+'manufacturing/tasks?'+q);
      if(!r.ok)throw Error();
      function show(state){
        const open=new Set(Array.from(box.querySelectorAll('details[open]'),d=>d.dataset.task));
        if(!current())return;
        // (11 Dec) NEEDS YOU (Activity) holds only what the owner can act on, inside the platform; nothing links out of the page. (11 Dec, the BOM:
        // less text before the component list) the automatic status items folded under one 'Status' line below the list (box.dataset.kind 'status'),
        // with the resolved records; (13 Dec) what needs the owner is in Activity alone
        const status=box.dataset.kind==='status',all=state.items.filter(i=>!i.resolution);
        const act=all.filter(needCanAct),info=all.filter(i=>!needCanAct(i)),items=status?info:act;
        box.replaceChildren();
        if(status){const d=box.closest('details');if(d){d.hidden=!items.length;d.querySelector('summary').textContent='Status · '+items.length;}}
        if(!items.length){document.dispatchEvent(new CustomEvent('board-needs'));return;}
        for(const row of items)box.append(needItem(row,open.has(row.key)));
        document.dispatchEvent(new CustomEvent('board-needs'));          // (the ACTIVITY header counts them)
      }
      let state=await r.json();
      if(!current())return;
      show(state);
      if(state.assemblyPending){
        if(state.revision)q.set('rev',state.revision);
        const checkQuery=new URLSearchParams(q);
        if(PROJECT && box.id==='activity-needs' && !new URLSearchParams(location.search).has('rev'))checkQuery.set('follow','latest');
        do {
          const checked=await fetch(PROJECT_PATH+'manufacturing/assembly-tasks?'+checkQuery);
          if(!checked.ok)throw Error();
          state=await checked.json();
          if(!current())return;
        } while(state.assemblyPending);
        show(state);
      }
    }catch{if(!current())return;box.textContent='Could not load engineering issues. ';const retry=document.createElement('button');retry.textContent='Retry';retry.onclick=()=>{delete box.dataset.request;activityNeeds(box);};box.append(retry);}
  }
  // (11 Dec) one engineering issue, opened in place: what it is, its part in X-ray while open, its documents and source in a viewer over the page,
  // the price comparison, and what the owner can do (enter the measurement, or record the confirmation and its source)
  function needCanAct(i){return !i.automatic || String(i.key).startsWith('measurement-') || !!(i.comparison && i.comparison.rows && i.comparison.rows.length);}
  function needParts(row){
    const V=window.BoardViewer,n=String(row.part||'').trim().toLowerCase();if(!V || !V.parts || !n)return [];
    const lab=p=>String(V.label(p.id)||'').toLowerCase();
    let ids=V.parts.filter(p=>lab(p)===n).map(p=>p.id);
    if(!ids.length)ids=V.parts.filter(p=>String(p.group||'').toLowerCase()===n).map(p=>p.id);
    if(!ids.length)ids=V.parts.filter(p=>lab(p).startsWith(n)).map(p=>p.id);
    return ids.slice(0,80);
  }
  function srcView(title,url){
    const d=document.createElement('dialog'),top=document.createElement('div'),h=document.createElement('b'),x=document.createElement('button'),f=document.createElement('iframe');
    d.className='srcview';top.className='srcview-top';h.textContent=title;x.type='button';x.className='btn';x.textContent='×';x.setAttribute('aria-label','Close');x.title='Close · Esc';
    f.src=url;f.title=title;top.append(h,x);d.append(top,f);d.onclose=()=>d.remove();BoardDialogs.open(d,{x,dirty:false});
  }
  function needLink(parent,title,url){
    let own=true;try{own=new URL(url,location.href).origin===location.origin;}catch(e){}
    if(own){const a=document.createElement('a');a.href=url;a.className='btn';a.textContent=title;a.onclick=e=>{if(e.button||e.metaKey||e.ctrlKey||e.shiftKey)return;e.preventDefault();srcView(title,a.href);};parent.append(a);}          // (a real link, opened over the page)
    else{const a=document.createElement('a');a.href=url;a.target='_blank';a.rel='noopener';a.textContent=title+' · opens '+new URL(url,location.href).hostname;parent.append(a);}
  }
  function needItem(row,isOpen){
    const d=document.createElement('details'),head=document.createElement('summary'),body=document.createElement('div');
    d.dataset.task=row.key;d.open=isOpen;d.className='need';body.className='need-body';
    head.textContent=row.part+' · '+row.task;
    if(row.evidence){const p=document.createElement('p');p.textContent=row.evidence;body.append(p);}
    let look=null;
    d.addEventListener('toggle',()=>{const V=window.BoardViewer;if(!V || !V.taskLook)return;
      if(d.open){const ids=needParts(row);if(ids.length)look=V.taskLook(ids);}else if(look){V.taskLookEnd(look);look=null;}});
    const links=document.createElement('div');links.className='need-links';
    for(const doc of row.documents || [])needLink(links,doc.title,doc.url);
    if(row.url && !String(row.url).includes('/bom?'))needLink(links,String(row.key).startsWith('cad-assembly-')?'Open assembly step':'Source',row.url);
    if(links.childNodes.length)body.append(links);
    if(row.comparison && row.comparison.rows && row.comparison.rows.length){
      const t=document.createElement('table'),hd=document.createElement('tr');t.className='grid need-compare';
      for(const c of row.comparison.columns || []){const th=document.createElement('th');th.textContent=c;hd.append(th);}t.append(hd);
      for(const cells of row.comparison.rows){const tr=document.createElement('tr');for(const v of cells){const td=document.createElement('td');td.textContent=v;tr.append(td);}t.append(tr);}
      body.append(t);
    }
    if(String(row.key).startsWith('measurement-')){
      const b=document.createElement('button');b.type='button';b.className='btn';b.textContent='Enter measurement';b.onclick=()=>ProjectMeasurements.open(PROJECT_ID);body.append(b);
    }else if(!row.automatic){
      const lab=document.createElement('label'),inp=document.createElement('input'),msg=document.createElement('small'),b=document.createElement('button');
      lab.className='need-field';lab.textContent='What you checked, and its source';inp.type='text';lab.append(inp);body.append(lab);
      let price=null;
      if(row.quote){
        const amt=document.createElement('input'),cur=document.createElement('select'),terms=document.createElement('select'),g=document.createElement('div');
        g.className='need-quote';amt.type='number';amt.min='0';amt.step='.01';amt.placeholder='Quoted total';amt.setAttribute('aria-label','Quoted total');
        for(const c of ['EUR','USD','GBP'])cur.append(new Option(c,c));for(const c of ['Delivered incl. tax','Delivered excl. tax','Parts only'])terms.append(new Option(c,c));
        g.append(amt,cur,terms);body.append(g);
        price=()=>{if(!amt.value.trim())throw Error('Enter the quoted price.');return {amount:+amt.value,currency:cur.value,terms:terms.value};};
      }
      b.type='button';b.className='btn';b.textContent='Record confirmation';
      b.onclick=async()=>{
        msg.textContent='';if(!inp.value.trim()){msg.textContent='Write what you checked and its source.';return;}
        b.disabled=true;
        try{
          const q=new URLSearchParams({kit:KIT,rear:REAR}),rev=await workspaceRevision();if(rev!=null)q.set('rev',rev);
          const payload={record:row.record,version:row.version,evidence:inp.value.trim()};if(price)payload.price=price();
          const r=await fetch(PROJECT_PATH+'manufacturing/resolve?'+q,{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':await bomToken()},body:JSON.stringify(payload)});
          const j=await r.json().catch(()=>({}));if(!r.ok)throw Error(j.error || 'Could not save it.');
          refreshRequirements();
        }catch(e){msg.textContent=e.message;}finally{b.disabled=false;}
      };
      body.append(b,msg);
    }
    d.append(head,body);return d;
  }
  function refreshRequirements(){
    for(const box of document.querySelectorAll('#activity-needs,#bom-status>section')){
      delete box.dataset.request;
      if(box.dataset.kind==='status' || !box.hidden)activityNeeds(box);
    }
  }
  document.addEventListener('measurement-saved',refreshRequirements);
  document.addEventListener('surface-check-saved',refreshRequirements);
  // below the All components table (the page online): the automatic status items folded under one Status line with the resolved records (a link that
  // opens over the page), a project's wires to cut. (13 Dec, for simplicity: what needs the owner is Activity's NEEDS YOU, the
  // delivery destination is Settings > Delivery)
  function bomEnd(end){
    if(!mfgOnline()){end.hidden=true;end.replaceChildren();return;}
    const keep=document.getElementById('bom-status');
    end.replaceChildren();end.hidden=false;
    let sd=keep;
    if(!sd){sd=document.createElement('details');sd.id='bom-status';sd.hidden=true;const sm=document.createElement('summary');sm.textContent='Status';const sb=document.createElement('section');sb.dataset.kind='status';sb.setAttribute('aria-label','Status, no action needed');sd.append(sm,sb);}
    end.append(sd);
    const sb=sd.querySelector('section');if(!sb.dataset.request)activityNeeds(sb);
    {          // (round 2) the engineering review records of these parts (what needs attention, what was resolved) on their own list, never hidden
      const q=new URLSearchParams({kit:KIT,rear:REAR}),rev=PROJECT?.revision ?? DATA.assembly?.projectRevision;if(rev!=null)q.set('rev',rev);
      const line=document.createElement('p'),label=document.createElement('span'),small=document.createElement('small'),link=document.createElement('a');
      line.className='shop-destination bom-review-line';small.textContent='History';link.href=PROJECT_PATH+'bom?'+q;link.textContent='Resolved records';link.onclick=e=>{if(e.button||e.metaKey||e.ctrlKey||e.shiftKey)return;e.preventDefault();srcView('Resolved records',link.href);};          // (11 Dec: opens over the page, never away from it)
      label.append(small,link);line.append(label);sd.querySelector('.bom-review-line')?.remove();sd.append(line);
    }
    if(PROJECT)wiresLine(end);
  }
  function bomStatus(){                                               // (11 Dec) each component's real-life progress: the Status column (component-progress.js)
    if(!/^https?:$/.test(location.protocol))return;
    const list=$('print-parts'),decorate=m=>m.decorateBom(list,{project:PROJECT_ID,token:bomToken});
    if(progressModule)decorate(progressModule);          // (12 Dec) loaded: the chips with the table, in the same frame
    else loadProgress().then(decorate).catch(e=>console.warn('BOM status',e));
  }
  // the progress module, loaded once (Manufacturing asks for it as it opens, so the table's first drawing already has it)
  let progressModule=null;
  const loadProgress=()=>import('/project-assets/component-progress.js').then(m=>progressModule=m);
  let bomPlace=null;          // (the delivery destination as Settings > Delivery last read it)
  async function bomToken(){
    const meta=document.querySelector('meta[name=project-token]');if(meta)return meta.content;
    const r=await fetch(PROJECT_PATH+'questions');if(!r.ok)throw Error('Open the paired project to change its delivery.');return (await r.json()).token;
  }
  // (11 Dec evening) the delivery destination is Settings > Delivery (settings.js; its rows: workshop.js destinationForm), the one
  // place it is changed: the BOM's line and a supplier panel's line open it there; a save draws the BOM's places and Manufacturing again
  async function readDestination(){
    const r=await fetch(PROJECT_PATH+'manufacturing/destination'),d=await r.json();
    if(!r.ok)throw Error(d.error || 'Could not read the delivery destination.');return d;
  }
  async function saveDestination(payload){
    const r=await fetch(PROJECT_PATH+'manufacturing/destination',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':await bomToken()},body:JSON.stringify({...payload,profile:true})});          // (16 Dec: the person's own place, kept for every project; manufacturers.save_destination)
    const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.error || 'Could not save the delivery destination.');
    bomPlace=await readDestination();resetBomModel();if(WS==='manufacturing')openManufacturing();          // (12 Dec: its currency, suppliers and prices follow)
    return bomPlace;
  }
  window.BoardSettings?.tab('delivery',{label:'Delivery',order:30,when:()=>/^https?:$/.test(location.protocol),
    mount:async(panel,o)=>{
      panel.innerHTML='<div class="sg"><label>Delivery</label><span class="muted">reading…</span></div>';
      try{
        const shop=await import('/project-assets/workshop.js');
        bomPlace=await readDestination();          // (read again each time: an agent may have set it since; a save carries its version)
        if(panel.isConnected)shop.destinationForm(panel,bomPlace,saveDestination,{focus:o.focus==='country'});
      }catch(error){const s=panel.querySelector('.sg>span');if(s){s.className='r';s.textContent=error.message;}}
    },
    focus:panel=>panel.querySelector('select')?.focus()});
  // the BOM's rows (12 Dec): one per family of the Browser's sections (its instances: the quantity), then the board's order lines no part stands for
  // (equipment and supplies) and a project's stock to buy. Each with what this page knows: how it is had, its spec and files, the board's prices (a
  // line shared by several rows is split by their instances); mfg-table.js completes the rest with the server's (suppliers, regions, quotes, currency)
  function bomRows(){
    const rows=[],groups=treeGroups(),use=new Map();
    if(!PROJECT)for(const g of groups)for(const k of g.kinds){const s=bomSrc(k.parts[0]);if(s && s.line)use.set(s.key,(use.get(s.key) || 0)+k.parts.length);}
    for(const g of groups)for(const k of g.kinds){
      if(k.parts.every(ghostP))continue;          // (a reference object is never made or bought)
      const p=k.parts[0],ids=k.parts.map(q=>q.id);
      rows.push(Object.assign({key:'k:'+k.key,section:g.path || g.label,name:k.label,ids,qty:ids.length},PROJECT?projectRow(p):boardRow(p,ids,use)));
    }
    return rows.concat(PROJECT?stockRows():boardLines());
  }
  const quoteDay=()=>{try{return new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',year:'numeric'}).format(new Date(R.quoteDate+'T12:00:00'));}catch{return R.quoteDate || 'its quote';}};
  const howOf=L=>(R.how?.[L.how] || L.how || 'Price')+(L.pack>1?' · sold in packs of '+L.pack:'')+(L.item==='estimate' && L.how!=='est'?' · an estimate':'');          // (a price of kind 'est' already reads 'estimate': never said twice)
  // (12 Dec, the checker: main listed every shop of a bought line) a line's shops: the first is its Source (and its region), the others listed under it
  const shopsOf=L=>(L.shops || []).filter(s=>s && s[0]).map(s=>({name:s[0],url:s[1] || ''}));
  function boardRow(p,ids,use){
    const s=bomSrc(p);
    if(s && s.made){
      const m=s.made,proc=m.proc || '',ext=f=>f.slice(f.lastIndexOf('.')+1).toUpperCase();
      return {kind:'made',madeHint:/print/i.test(proc)?'printing':/bent/.test(proc)?'bend':'laser',material:m.mat || '',spec:[m.mat,m.t?m.t+' mm':'',proc].filter(Boolean).join(' · '),
        price:m.usd1!=null?{amount:m.usd1*ids.length/(m.qty || ids.length),currency:'USD',supplier:'PCBWay',estimate:m.quote==='changed',          // (the quote's supplier: the row says so when another is chosen)
          basis:'PCBWay quote of '+quoteDay()+(m.quote==='changed'?', for the part before its V9 change: quote it again':m.quote==='byhand'?', read by hand':'')}:null,
        noPrice:m.quote==='print'?'Printed: no price recorded yet':'A new part: no quote yet',
        files:(m.files || []).map(f=>({label:ext(f),href:orderURL(m,f),download:ext(f)!=='PDF'}))};
    }
    if(s && s.line){
      const L=s.line,[shop={name:'',url:''},...shops]=shopsOf(L),n=use.get(s.key) || ids.length;
      if(/^IN LINE\b/.test(L.what))          // (sourcing8: the same article as another order line, bought there in its packs: its cost is counted there, never 0.00 as if free)
        return {kind:'buy',spec:L.what,supplier:shop,shops,inLine:true,price:{amount:0,currency:'EUR',basis:'Bought with another order line of the same article: its cost is counted there'}};
      return {kind:'buy',spec:L.what,supplier:shop,shops,
        price:{amount:(+L.cost || 0)*ids.length/n,currency:'EUR',estimate:L.item==='estimate',basis:howOf(L)+(n>ids.length?' · its order line covers '+n+' parts':'')}};
    }
    if(p.src==='REUSE' || (KIT==='mine' && /\byours\b/i.test(p.name)))return {kind:'owned',price:{amount:0,currency:'EUR',basis:'Owned: already yours'},statusDefault:'stock'};
    if(/\byours\b/i.test(p.name))return {kind:'included',price:{amount:0,currency:'EUR',basis:'Comes with the public kit\'s part it sits in'}};          // (e.g. a hub spacer: in the Maytech wheel)
    if(/^pem/.test(p.id))return {kind:'included',price:{amount:0,currency:'EUR',basis:'Pressed in by the maker of its part'}};
    return {kind:'unknown',noPrice:'No order line and no made part yet'};
  }
  function boardLines(){          // (the order lines no part stands for: tapes, glues, wire, tools; the public kit's own; the owned charger)
    const out=[],add=(lines,prefix)=>(lines || []).forEach((line,i)=>{
      if(!(line.qty>0) || Object.values(R.pi).some(ref=>ref[prefix]===i))return;
      if(prefix==='l' && KIT==='public' && /YOUR KIT ONLY/i.test(line.what))return;
      const [shop={name:'',url:''},...shops]=shopsOf(line),key='line:'+line.what.slice(0,150);
      out.push({key,section:'Equipment and supplies',name:line.what,ids:[],pgIds:[key],qty:line.qty,kind:'buy',spec:[line.pick,line.note].filter(Boolean).join(' · ').slice(0,300),
        supplier:shop,shops,price:{amount:+line.cost || 0,currency:'EUR',basis:howOf(line)}});
    });
    add(R.lines,'l');if(KIT==='public')add(R.plines,'p');
    if(KIT==='mine'){const key='line:Personal battery charger (10S)';          // (12 Dec: an owned item is In stock, never Needed, until set otherwise)
      out.push({key,section:'Equipment and supplies',name:'Personal battery charger (10S)',ids:[],pgIds:[key],qty:1,kind:'owned',price:{amount:0,currency:'EUR',basis:'Owned: already yours'},statusDefault:'stock'});}
    return out;
  }
  // A flat part has a 1:1 cut file (DXF) besides its drawing and STEP.
  function projectRow(p){
    const spec=p.manufacturing || {},purchase=spec.purchase || {},order=spec.orderSource,process=String(spec.process || '');
    const bought=/^\s*(purchased|bought|buy\b|supplied|from (the )?(catalog|supplier|shop)|stock part|owner'?s|reused?\b|yours\b)/i.test(process);
    const owned=/owner (already )?(has|have|owns)|owner'?s|already own|\breused?\b|\byours\b/i.test(process);
    const file=PROJECT_PATH+'history/drawing.pdf?'+new URLSearchParams({rev:PROJECT.revision,part:p.id});
    const mpn=[purchase.manufacturer,purchase.mpn].filter(Boolean).join(' '),shop=order && order.kind!=='material';
    // (12 Dec, the checker: main's BOM had them) a bought part: its shop in Source, its part number a link to its maker's page; every component its
    // drawing (PDF) and its 3D file (STEP), a flat part made here its cut file (DXF: a bought part is never cut, and 'plated' is no plate)
    return {kind:owned?'owned':bought?'buy':'made',process,material:spec.material || p.mat || '',bomKey:p.bom,orderKind:order?.kind || '',
      spec:bought?mpn || spec.material || '':[spec.material || p.mat,process.length<=70?process:''].filter(Boolean).join(' · '),
      maker:bought && purchase.mpn && purchase.catalog?{name:purchase.manufacturer || '',mpn:purchase.mpn,url:purchase.catalog}:null,
      supplier:bought?{name:(shop && order.label) || purchase.manufacturer || spec.supplier || '',url:(shop && order.url) || purchase.catalog || ''}:spec.supplier?{name:spec.supplier,url:''}:null,
      files:[{label:'PDF',href:file},{label:'STEP',href:file.replace('/drawing.pdf?','/drawing.step?'),download:true},...(p.dxfAvailable?[{label:'DXF',href:file.replace('/drawing.pdf?','/drawing.dxf?'),download:true}]:[])],
      ...(owned?{price:{amount:0,currency:'EUR',basis:'Owned: already yours'},statusDefault:'stock'}:{})};
  }
  function stockRows(){          // (a project's bars and sheets to buy, and the materials parts are cut from; a bar's or sheet's cut plan opens from its row)
    const out=[],seen=new Set(),row=(name,qty,spec,label,url,plan)=>{const key='line:'+String(name).slice(0,150);out.push({key,section:'Materials to buy',name,ids:[],pgIds:[key],qty,kind:'buy',spec,supplier:{name:label || '',url:url || ''},plan});};
    (PROJECT.linearStock || []).forEach((g,i)=>{seen.add(g.url);row(g.sku,(g.bars || []).length || null,(g.issues || []).length?g.issues.join(' '):(g.bars || []).length+' × '+g.lengthMm+' mm',g.label,g.url,(g.bars || []).length?{kind:'linear',index:i,label:'Cut list'}:null);});
    (PROJECT.sheetStock || []).forEach((g,i)=>{seen.add(g.url);row(g.sku,(g.sheets || []).length || null,(g.issues || []).length?g.issues.join(' '):(g.sheets || []).length+' × '+g.lengthMm+' × '+g.widthMm+' mm',g.label,g.url,(g.sheets || []).length?{kind:'sheet',index:i,label:'Cut plan'}:null);});
    const mats=new Map();
    for(const p of parts){if(offVariant(p) || ghostP(p))continue;const spec=p.manufacturing || {},o=spec.orderSource;if(o && o.kind==='material' && o.url && !seen.has(o.url) && !mats.has(o.url))mats.set(o.url,{name:spec.material || p.mat || o.label,label:o.label});}
    for(const [url,m] of mats)row(m.name,null,'',m.label,url,null);
    return out;
  }
  // a bar's cut list, a sheet's cutting diagrams (guillotine cuts) and its parts: in a pop-up from its row in Materials to buy (the panel keeps one list)
  function cutPlanHTML(plan){
    if(plan.kind==='linear'){
      const g=(PROJECT.linearStock || [])[plan.index];if(!g)return '';
      return '<p class="shop-mini">'+esc(g.kerfMm)+' mm kerf · '+esc(g.endLossMm)+' mm trim per end</p>'+
        g.bars.map((bar,i)=>'<p>Bar '+(i+1)+' · '+bar.cuts.map(cut=>esc(cut.lengthMm)+' mm ('+esc(cut.part)+')').join(' + ')+' · '+esc(bar.offcutMm)+' mm spare</p>').join('');
    }
    const sheet=(PROJECT.sheetStock || [])[plan.index];if(!sheet)return '';
    const names=Object.fromEntries(sheet.cuts.map(c=>[c.part,c.name]));
    const svg=(s,n)=>{
      const L=sheet.lengthMm,W=sheet.widthMm,k=260/L,h=W*k;
      const rects=s.pieces.map(p=>{
        const x=p.x*k,y=(W-p.y-p.widthMm)*k,w=p.lengthMm*k,hh=p.widthMm*k,label=byId[p.part]?labelOf(byId[p.part]):(names[p.part]||p.part);
        const text=w>34&&hh>11?'<text x="'+(x+w/2)+'" y="'+(y+hh/2)+'" text-anchor="middle" dominant-baseline="middle" font-size="'+Math.min(8,hh/2.2)+'">'+esc(label.slice(0,Math.max(4,Math.floor(w/5))))+'</text>':'';
        return '<g data-part="'+esc(p.part)+'"><title>'+esc(label)+' · '+p.lengthMm+' × '+p.widthMm+' mm'+(p.rotated?' (turned)':'')+'</title><rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+hh+'"/>'+text+'</g>';
      }).join('');
      return '<figure class="sheet-plan"><svg viewBox="-1 -1 '+(260+2)+' '+(h+2)+'" role="img" aria-label="Sheet '+n+' cutting diagram"><rect class="sheet" x="0" y="0" width="260" height="'+h+'"/>'+rects+'</svg><figcaption>Sheet '+n+' · '+s.usedPercent+' % used</figcaption></figure>';
    };
    const list='<table class="cut-list"><thead><tr><th scope="col">Part</th><th scope="col">L × W mm</th></tr></thead><tbody>'+sheet.cuts.map(c=>'<tr><td>'+esc(byId[c.part]?labelOf(byId[c.part]):c.name)+'</td><td>'+c.lengthMm+' × '+c.widthMm+'</td></tr>').join('')+'</tbody></table>';
    return '<div class="sheet-plans">'+sheet.sheets.map((s,i)=>svg(s,i+1)).join('')+list+'</div>';
  }
  function openCutPlan(row,origin){
    if(!SHOP)return;
    const {body}=SHOP.sheet(row.plan.label+' · '+row.name,origin,'wide');
    body.insertAdjacentHTML('beforeend',cutPlanHTML(row.plan));
  }
  // a project's wires to cut (its wiring solve): one line below the BOM, the cut list and the wire to buy in a pop-up
  function wiresLine(end){
    const w=PROJECT?.wiring;if(!w || !w.cutList?.length || !SHOP)return;
    const line=document.createElement('p'),words=document.createElement('span'),small=document.createElement('small'),strong=document.createElement('strong'),b=document.createElement('button');
    line.className='mfg-line mfg-wires';small.textContent='Wires to cut';strong.textContent=w.cutList.length+(w.cutList.length===1?' wire':' wires');words.append(small,strong);
    b.type='button';b.className='ib mfg-tool';b.title=b.ariaLabel='Wires to cut: the cut list, the wire to buy, the files';b.setAttribute('aria-label',b.title);
    b.innerHTML=UIKit.icon('next');
    b.onclick=()=>{const {body}=SHOP.sheet('Wires to cut',b,'wide');body.insertAdjacentHTML('beforeend',wiringBomHTML());};
    line.append(words,b);end.append(line);
  }
  function wiringBomHTML(){                                           // (9 Dec) the revision's wiring solve: wires to cut, wire to buy per gauge and colour, its files
    const w=PROJECT?.wiring;if(!w || !w.cutList?.length)return '';
    const rows=w.cutList.map(r=>'<tr data-q="'+esc((r.tag+' '+r.frm+' '+r.to+' '+r.color).toLowerCase())+'"><th scope="row"><span class="wire-swatch" style="background:'+esc(r.hex||'#8c8f94')+'"></span>'+esc(r.tag)+'<small>'+esc(r.frm)+' → '+esc(r.to)+'</small></th><td>'+(r.lead?'lead':esc(r.cutMm)+' mm')+'<small>'+esc([r.gauge,r.color].filter(Boolean).join(' · '))+'</small></td></tr>').join('');
    const buy=new Map();for(const r of w.cutList)if(!r.lead){const k=[r.gauge,r.color].filter(Boolean).join(' '),v=buy.get(k)||0;buy.set(k,v+(+r.cutMm||0));}
    const total=[...buy].map(([k,mm])=>esc(k)+' '+(mm/1000).toFixed(2)+' m').join(' · ');
    const files=[['schematic_pdf','Schematic · PDF'],['cut_list','Cut list · CSV'],['carrier','Wire carrier · STL'],['schematic_svg','Schematic · SVG']].filter(f=>w.files?.[f[0]])
      .map(f=>'<a class="btn" href="'+esc(PROJECT_PATH+'history/wiring/'+encodeURIComponent(w.files[f[0]])+'?rev='+PROJECT.revision)+'"'+(f[0]==='schematic_pdf'?' target="_blank" rel="noopener"':' download')+'>'+f[1]+'</a>').join(' ');
    return '<div class="bgp"><table class="project-bom"><caption>Wires to cut</caption><thead><tr><th scope="col">Wire</th><th scope="col">Cut</th></tr></thead><tbody>'+rows+'</tbody></table>'+
      (total?'<p class="small">Wire to buy: '+total+'</p>':'')+(files?'<p class="as-wiring-files">'+files+'</p>':'')+'</div>';
  }
  // ---------------- v5 LOADS: how each stress case is applied (out/loads8.json: study/loads_export.py reads fea8.py's cases), drawn on the model: each foot's pad on its deck and
  // its force, the tyres' ground forces, the hinge's moment. (12 Dec) the forces are moved ON THE MODEL: an orange force or its pad is dragged to move that foot on
  // its deck, a corner of the pad to change the pad's size (Shift: 10 mm steps); the bar over the 3D (load-edit.js) shows the foot's numbers to type, RESET, RUN THIS CASE
  // (a named run, Compute's pop-up: compute.py takes the moved feet, fea8.py FEA_FEET) and EXIT. Nothing on the left runs or sends anything: asking for a new test goes to
  // the chat (load-edit.js) ----------------
  var LDS = R.loads && R.loads.cases && R.loads.cases.length ? R.loads : null, LC = null, LE = {}, LEDIT = { on: false, foot: 0 };
  var PAD_MIN = 40, PAD_LONG = 300;                                    // mm: the smallest pad, the longest one along the board (across: the deck's width)
  function lcase() { return LDS ? LDS.cases.filter(function (c) { return c.id === LC; })[0] || null : null; }
  function lpad0(f) { var s = f.size && f.size.length === 2 ? f.size : [LDS.pad_mm || 100, LDS.pad_mm || 100]; return [+s[0], +s[1]]; }          // [along x, across z]
  function ledit(c) { if (!LE[c.id]) LE[c.id] = lkept(c) || { feet: c.feet.map(function (f) { var s = lpad0(f); return { x: f.x, z: f.z, f: -f.F[1], l: s[0], w: s[1] }; }) }; return LE[c.id]; }
  // (12 Dec, checker: 'Moved loads silently disappear on a reload') the moved loads of each case stay in this tab (sessionStorage, per design) until RESET, also
  // over a reload (a restarted dashboard asks for one); a tab without storage keeps them until the page is left
  var LKEY = 'folding-board-loads|' + (R.design || '');
  function lstore(v) { try { if (v === undefined) return JSON.parse(sessionStorage.getItem(LKEY) || '{}') || {}; sessionStorage.setItem(LKEY, JSON.stringify(v)); } catch (e) { /* no storage: this page only */ } return {}; }
  function lkept(c) {
    var k = lstore()[c.id], ok = k && Array.isArray(k.feet) && k.feet.length === c.feet.length && k.feet.every(function (q) { return Array.isArray(q) && q.length === 5 && q.every(function (n) { return typeof n === 'number' && isFinite(n); }); });
    var t = function (v) { return typeof v === 'string' ? v.slice(0, 80) : ''; };
    return ok ? { feet: k.feet.map(function (q) { return { x: q[0], z: q[1], f: q[2], l: q[3], w: q[4] }; }), run: t(k.run), going: t(k.going), goingName: t(k.goingName) } : null;
  }
  function lkeep(c) { var all = lstore(), e = LE[c.id]; if (e && (editedLoads(c) || e.run || e.going)) all[c.id] = { feet: e.feet.map(function (f) { return [f.x, f.z, f.f, f.l, f.w]; }), run: e.run || '', going: e.going || '', goingName: e.goingName || '' }; else delete all[c.id]; lstore(all); }
  function ltyres(c, e) {                                            // the tyres' ground forces from the feet as edited (case_loads' statics: the front takes the feet's moment / W)
    var Ft = 0, M = 0, out = {}; e.feet.forEach(function (f) { Ft += f.f; M += f.x * f.f; }); var Rf = M / LDS.W;
    [['rear', Ft - Rf, 0], ['front', Rf, LDS.W]].forEach(function (q) { out[q[0]] = { at: [q[2], 0, 0], F: [c.tyres[q[0]].F[0], q[1], -c.side * q[1]] }; });
    return out;
  }
  var UNIT = 'kN', UNIT_KEY = 'folding-board-unit', UNEXT = { kN: 'kg', kg: 'rider', rider: 'kN' };          // (5 Dec) forces in kN, kg or × the rider's weight (130 kg: 1275 N); moments in N·m or kg·m
  try { UNIT = localStorage.getItem(UNIT_KEY) || 'kN'; } catch (e) { /* no storage: kN */ } if (!UNEXT[UNIT]) UNIT = 'kN';
  function riderN() { return ((LDS && LDS.rider_kg) || 130) * 9.81; }
  function kNs(v) { var a = Math.abs(v); return UNIT === 'kg' ? (a / 9.81).toFixed(0) + ' kgf' : UNIT === 'rider' ? (a / riderN()).toFixed(1) + '× rider' : (a / 1000).toFixed(2) + ' kN'; }
  function Nms(v) { return UNIT === 'kN' ? v.toFixed(0) + ' N·m' : (v / 9.81).toFixed(0) + ' kgf·m'; }
  function labSvg(x, y, t, cls) { var w = t.length * 6.8 + 12; return '<g class="mlab' + (cls ? ' ' + cls : '') + '"><rect x="' + f1(x - w / 2) + '" y="' + f1(y - 10) + '" width="' + f1(w) + '" height="20" rx="2"/><text x="' + f1(x) + '" y="' + f1(y + 4) + '" text-anchor="middle">' + esc(t) + '</text></g>'; }
  function loadTip(at,F){
    var magnitude=Math.hypot.apply(null,F),distance=Math.max(60,magnitude*.07);
    return magnitude?at.map(function(n,i){return n-F[i]*distance/magnitude;}):at.slice();
  }
  function footMoved(c,i){                                           // this foot differs from the case's own: its place, its force or its pad
    var f=ledit(c).feet[i],o=c.feet[i],p=lpad0(o);
    return Math.abs(f.x-o.x)>1e-8 || Math.abs(f.z-o.z)>1e-8 || Math.abs(f.f+o.F[1])>1e-7 || Math.abs(f.l-p[0])>1e-8 || Math.abs(f.w-p[1])>1e-8;
  }
  function editedLoads(c){ return ledit(c).feet.some(function(f,i){return footMoved(c,i);}); }
  // A pad on its deck: the deck's top under each point (the solver loads the deck's top faces inside that window), kept until the foot changes
  var PADS = new Map();
  function footDeck(c,i){ return byId['deck_'+(c.feet[i].half==='rear'?'r':'f')] || null; }
  function onDeck(deck,x,z,y){
    if(deck?.g){const pt=hitPart(deck,{o:[x,deck.g.hi[1]+LDS.W,z],d:[0,-1,0]});if(pt)return xfP(partM(deck),pt);}
    return [x,y,z];
  }
  function padOf(c,i){                                               // {at: the foot's point on the deck, ring: the pad's outline on the deck, corners}
    var f=ledit(c).feet[i],deck=footDeck(c,i),key=[c.id,i,f.x,f.z,f.l,f.w,KIT,REAR].join('|'),hit=PADS.get(key);
    if(hit)return hit;
    var y=c.feet[i].y||LDS.YT,hx=f.l/2,hz=f.w/2,ring=[],C=[[-1,-1],[1,-1],[1,1],[-1,1]],n=3;
    for(var k=0;k<4;k++){var a=C[k],b=C[(k+1)%4];for(var s=0;s<n;s++){var t=s/n;ring.push(onDeck(deck,f.x+hx*(a[0]+(b[0]-a[0])*t),f.z+hz*(a[1]+(b[1]-a[1])*t),y));}}
    hit={at:onDeck(deck,f.x,f.z,y),ring:ring,corners:C.map(function(q,k){return ring[k*n];})};
    if(PADS.size>64)PADS.clear();PADS.set(key,hit);return hit;
  }
  function appliedLoads(c){
    var edits=ledit(c),tyres=ltyres(c,edits),out=[],v=viewRun(c);
    edits.feet.forEach((f,i)=>{
      var side=c.feet[i].half,run=side==='rear' && REAR==='plain'?'plain':side;
      if(c.half!=='both' && side!==c.half || f.f<=0)return;
      // (ANA2) a named run shown: each foot where ITS solver loaded it (compute.py solved: the pad asked for, or the deck's whole width when that pad could
      // not carry it); the case's own loads: where the published run loaded them; moved loads not run yet: the pad as asked (dashed)
      var solved=v?(v.solved && v.solved[run] && v.solved[run][i]) || null:!footMoved(c,i) && LDS.analysis?.runs[run]?.[c.id]?.feet[i],pad=padOf(c,i);
      out.push({at:solved?solved.at:pad.at,force:[0,-f.f,0],rings:solved?solved.rings:[pad.ring],foot:i,draft:!solved});
    });
    for(var side of ['rear','front']){
      if(c.half!=='both' && c.half!==side)continue;
      var t=tyres[side],F=t.F.slice(),horizontal=c.tyres[side].longitudinalAt;
      if(horizontal && Math.abs(F[0])>.01){out.push({at:horizontal,force:[F[0],0,0],reaction:true});F[0]=0;}
      if(Math.hypot(...F)>.01)out.push({at:c.tyres[side].at,force:F,reaction:true});
    }
    return out;
  }
  function frameLoads(){
    var c=lcase();if(!c||!cv.clientWidth||!cv.clientHeight)return;
    land();          // (11 Dec: the projection stays the owner's choice; orthographic only when the owner turns it on)
    fitView(null,null,appliedLoads(c).map(q=>loadTip(q.at,q.force)));cam.dist=clampDist(cam.dist*1.08);dirty();
  }
  // (12 Dec, checker) moving and sizing never clash: in each foot, the pad, the force and its line come first, the pad's corners next (set off from the grip
  // when the pad is small on the screen, so a corner never sits on the grip), the grip last, on top, with a press area round it; a finger gets larger areas
  var COARSE=matchMedia('(pointer: coarse)'),PADC=[[-1,-1],[1,-1],[1,1],[-1,1]];          // (a pad's corners, padOf's order: -x -z, +x -z, +x +z, -x +z)
  function lcoarse(){ return COARSE.matches || innerWidth<=820; }
  function footShown(c,i){ return c.half==='both' || c.feet[i].half===c.half; }          // (a half's own case draws only the feet on that half; the other one only sets the wheel forces)
  function cornerSpots(t,cs,min){                                    // each corner's handle on the screen: at the corner, or set off along the diagonal to at least min px from the grip
    return cs.map(function(p,k){
      var v=[p[0]-t[0],p[1]-t[1]],d=Math.hypot(v[0],v[1]);if(d>=min)return p;
      if(d<0.5){var o=cs[(k+2)%4];v=[p[0]-o[0],p[1]-o[1]];d=Math.hypot(v[0],v[1]);if(d<0.5){v=[PADC[k][0],PADC[k][1]];d=Math.SQRT2;}}
      return [t[0]+v[0]/d*min,t[1]+v[1]/d*min];
    });
  }
  // (ANA2, checker: the pad's size and its corners covered other labels) the edited foot is laid out against every other label on the model (the wheels'
  // forces, each foot's force, the hinge's moment): a corner's handle is set off further along its diagonal until it is clear of them; the pad's size goes
  // under the pad, else over it, to its right or its left, wherever it covers no label, no handle and no grip (and stays in the view)
  function labBox(x,y,t){ var w=t.length*6.8+12; return {l:x-w/2,r:x+w/2,t:y-10,b:y+10}; }          // (labSvg's rectangle)
  function sqBox(p,n){ return {l:p[0]-n/2,r:p[0]+n/2,t:p[1]-n/2,b:p[1]+n/2}; }
  function boxOver(a,b){ return Math.max(0,Math.min(a.r,b.r)-Math.max(a.l,b.l))*Math.max(0,Math.min(a.b,b.b)-Math.max(a.t,b.t)); }
  function loadLabels(c,A){                                          // every label on the model but the pad's size, as loadsSvg draws them
    var out=[];
    A.forEach(function(q){
      if(q.foot==null){var s0=toScreen(loadTip(q.at,q.force)),t0=toScreen(q.at);if(s0 && t0)out.push(labBox(s0[0],s0[1]+15,kNs(Math.hypot(...q.force))));return;}
      var s=footShown(c,q.foot) && toScreen(q.at) && toScreen(loadTip(q.at,q.force));if(s)out.push(labBox(s[0],s[1]-13,kNs(ledit(c).feet[q.foot].f)));
    });
    var hg=!editedLoads(c) && c.hinge?.[c.half==='front'?'front':'rear'],ps=toScreen([LDS.XH,LDS.Y0,0]);
    if(hg && ps)out.push(labBox(ps[0],ps[1]+22,'HINGE '+Nms(Math.hypot(...hg.M_Nm))));
    return out;
  }
  function padLayout(c,i,A){                                         // the edited foot: {t: its grip, cs: its pad's corners, spots: their handles, hs, size: {x, y, text}}
    var q=A.find(function(a){return a.foot===i;}),pad=padOf(c,i),t=toScreen(q?q.at:pad.at),f=ledit(c).feet[i];if(!t)return null;
    var big=lcoarse(),hs=big?32:14,cs=pad.corners.map(toScreen);if(!cs.every(Boolean))return {t:t,cs:null};
    // a handle covers a label with what it shows (its 10 px square, and a margin); it is set off at most 30 px further, else it stays where it was
    var labs=loadLabels(c,A),clear=function(b,L){return !L.some(function(x){return boxOver(b,x)>0;});};
    var spots=cornerSpots(t,cs,big?36:20).map(function(p0,k){
      var v=[p0[0]-t[0],p0[1]-t[1]],d=Math.hypot(v[0],v[1]),p=p0;if(d<0.5){v=PADC[k].slice();d=Math.SQRT2;}
      for(var n=0;n<5 && !clear(sqBox(p,14),labs);n++)p=[p[0]+v[0]/d*6,p[1]+v[1]/d*6];
      return clear(sqBox(p,14),labs)?p:p0;
    });
    var text=Math.round(f.l)+' × '+Math.round(f.w)+' mm',w=text.length*6.8+12,gap=big?28:18,W=cv.clientWidth,H=cv.clientHeight;
    var pick=function(by,s){return spots.reduce(function(a,p){return p[by]*s>a[by]*s?p:a;},spots[0]);},lo=pick(1,1),up=pick(1,-1),rt=pick(0,1),lt=pick(0,-1);
    var avoid=labs.concat(spots.map(function(p){return sqBox(p,hs);})),o0=cv.getBoundingClientRect();
    A.forEach(function(a){if(a.foot!=null && footShown(c,a.foot)){var g=toScreen(a.at);if(g)avoid.push(sqBox(g,(big?18:10)*2));}});
    ['tools','vt','vc','le-bar'].forEach(function(id){var e=$(id),r=e && !e.hidden && e.getClientRects().length?e.getBoundingClientRect():null;if(r)avoid.push({l:r.left-o0.left,r:r.right-o0.left,t:r.top-o0.top,b:r.bottom-o0.top});});          // (the controls over the 3D)
    var best=null,score=Infinity,dx=hs/2+6+w/2;
    [[lo[0],lo[1]+gap],[up[0],up[1]-gap],[rt[0]+dx,rt[1]],[lt[0]-dx,lt[1]],[rt[0]+dx,lo[1]+gap],[lt[0]-dx,lo[1]+gap],[rt[0]+dx,up[1]-gap],[lt[0]-dx,up[1]-gap],
     [lo[0],lo[1]+gap+24],[up[0],up[1]-gap-24]].forEach(function(p,n){          // (under, over, right, left, the four diagonals, then farther under and over)
      var b=labBox(p[0],p[1],text),out=(b.r-b.l)*(b.b-b.t)-boxOver(b,{l:0,r:W,t:0,b:H}),o=avoid.reduce(function(s,x){return s+boxOver(b,x);},0)+out*4+(n>3?20*(n>7?2:1):0);          // (the farther places only when they cover less)
      if(o<score-0.5){score=o;best=p;}
    });
    // (no place that covers nothing, as on a crowded phone: no size label; the bar shows the same numbers, PAD length × width)
    return {t:t,cs:cs,spots:spots,hs:hs,size:score<=0.5?{x:best[0],y:best[1],text:text}:null};
  }
  function loadsSvg(){                                               // each foot: its pad, its force and a grip to drag; the one being edited: its pad's corners and size
    var c=lcase();if(!c)return '';
    var h='',edit=LEDIT.on,P=[],big=lcoarse(),A=appliedLoads(c),lay=edit && footShown(c,LEDIT.foot)?padLayout(c,LEDIT.foot,A):null;
    for(var q of A){if(q.foot!=null)continue;var s0=toScreen(loadTip(q.at,q.force)),t0=toScreen(q.at);if(s0 && t0)h+=arrow(s0,t0,'var(--link)',null)+labSvg(s0[0],s0[1]+15,kNs(Math.hypot(...q.force)));}
    ledit(c).feet.forEach(function(f,i){
      if(!footShown(c,i))return;
      var q=A.find(function(a){return a.foot===i;}),pad=padOf(c,i),t=toScreen(q?q.at:pad.at);if(!t)return;
      var s=q?toScreen(loadTip(q.at,q.force)):null,on=edit && LEDIT.foot===i,grip=' data-g="f" data-i="'+i+'"',name='Foot '+(i+1)+' · '+c.feet[i].half+' half';
      h+='<g class="lfoot'+(on?' on':'')+(!q || q.draft?' draft':'')+'" data-foot="'+i+'"><title>'+esc(name)+' · drag to move it'+(on?', drag a corner to size its pad':', click for its numbers')+'</title>';
      var rings=q?q.rings:[pad.ring];
      if(rings?.length)h+='<path class="lpad h2"'+grip+' fill-rule="evenodd" d="'+AnalysisView.path(rings,toScreen)+'"/>';
      if(on && q && !q.draft)h+='<path class="lpad lwin"'+' d="'+AnalysisView.path([pad.ring],toScreen)+'"/>';          // (the pad as asked, over the faces the run loaded)
      if(s){var dx=t[0]-s[0],dy=t[1]-s[1],L=Math.hypot(dx,dy)||1;
        h+=arrow(s,t,'var(--orange)',null)+'<line class="h lgrab"'+grip+' x1="'+f1(s[0])+'" y1="'+f1(s[1])+'" x2="'+f1(t[0]-dx/L*8)+'" y2="'+f1(t[1]-dy/L*8)+'" stroke="transparent" stroke-width="'+(big?28:18)+'"/>';}
      if(on && lay && lay.cs){
        var cs=lay.cs,hs=lay.hs;
        lay.spots.forEach(function(p,k){var o=cs[(k+2)%4],at=' data-g="c" data-i="'+i+'" data-c="'+k+'" style="cursor:'+((cs[k][0]-o[0])*(cs[k][1]-o[1])>0?'nwse-resize':'nesw-resize')+'"';
          h+='<rect class="lchit h2"'+at+' x="'+f1(p[0]-hs/2)+'" y="'+f1(p[1]-hs/2)+'" width="'+hs+'" height="'+hs+'"/><rect class="lcorner h2"'+at+' x="'+f1(p[0]-5)+'" y="'+f1(p[1]-5)+'" width="10" height="10" rx="1"/>';});
        if(lay.size)P.push(labSvg(lay.size.x,lay.size.y,lay.size.text,'lsize'));
      }
      h+='<circle class="lhit h2"'+grip+' cx="'+f1(t[0])+'" cy="'+f1(t[1])+'" r="'+(big?18:10)+'"/><circle class="lgrip h2"'+grip+' cx="'+f1(t[0])+'" cy="'+f1(t[1])+'" r="'+(big?8:6)+'"/>';
      if(s)h+=labSvg(s[0],s[1]-13,kNs(f.f),'lforce').replace('<g class="mlab lforce"','<g class="mlab lforce"'+grip);          // (its number is part of the force: a press on it takes the foot too)
      h+='</g>';
    });
    var hg=!editedLoads(c) && c.hinge?.[c.half==='front'?'front':'rear'],ps=toScreen([LDS.XH,LDS.Y0,0]);
    if(hg && ps)h+=labSvg(ps[0],ps[1]+22,'HINGE '+Nms(Math.hypot(...hg.M_Nm)));
    return h+P.join('');
  }
  // the feet as edited, kept on their own deck: the whole pad on it (never across the hinge, never over its sides: the solver balances each foot on its own deck's
  // top faces inside the pad), the pad from 40 mm to 300 along and the deck's width across. Moving keeps the pad's size; sizing keeps the foot where it is
  function deckBox(c,i){ var d=footDeck(c,i); return d && d.g ? bounds([d],false,true) : null; }
  function lclamp(c,i,f,v){                                          // only what was changed (v): a force; a place (the pad's size kept); a size (the foot kept where it is)
    var b=deckBox(c,i),rear=c.feet[i].half==='rear',hw=LDS.deck_hw,lo=b?b.lo[0]:rear?60:LDS.XH,hi=b?b.hi[0]:rear?LDS.XH:LDS.W-60;
    if(rear)hi=Math.min(hi,LDS.XH);else lo=Math.max(lo,LDS.XH);
    var r=function(n){return Math.round(n*10)/10;},k=function(n,a,z){return Math.max(a,Math.min(z,n));};          // (rounded to 0.1 first, then held inside: at a limit a value is the limit)
    if(v.f!=null)f.f=Math.round(k(f.f,0,20000)*10)/10;
    if(v.x!=null || v.z!=null){f.x=k(r(f.x),lo+f.l/2,hi-f.l/2);f.z=k(r(f.z),-hw+f.w/2,hw-f.w/2);}
    else if(v.l!=null || v.w!=null){
      f.l=Math.min(k(r(f.l),PAD_MIN,PAD_LONG),2*Math.max(0,Math.min(f.x-lo,hi-f.x)));f.w=Math.min(k(r(f.w),PAD_MIN,2*hw),2*Math.max(0,Math.min(f.z+hw,hw-f.z)));
    }
  }
  function lnotify(){ try{document.dispatchEvent(new CustomEvent('board-loads',{detail:loadState()}));}catch(e){ /* a listener's own error stays there */ } }
  var lsyncQ=0;
  function loadsSoon(){ if(!lsyncQ)lsyncQ=requestAnimationFrame(function(){lsyncQ=0;loadsSync();}); }          // (a drag: the panel's numbers and sketch once a frame)
  function setFoot(i,v){                                             // a foot's numbers from a drag or the bar: {x, z, f (N), l, w}; clamped, then drawn everywhere
    var c=lcase(),f=c && ledit(c).feet[i];if(!f)return null;
    var w={};['x','z','f','l','w'].forEach(function(k){if(v[k]!=null && isFinite(+v[k])){f[k]=+v[k];w[k]=1;}});
    var e=ledit(c);e.going='';if(e.run){e.run='';caseMaps();}          // (a named run was shown or is running: these loads are not its loads any more)
    lclamp(c,i,f,w);lkeep(c);loadsSoon();lnotify();dirty();return Object.assign({},f);
  }
  function loadSelect(i){ var c=lcase();if(!c || !ledit(c).feet[i] || !footShown(c,i))return; var was=LEDIT.on && LEDIT.foot===i; LEDIT.on=true;LEDIT.foot=i;if(!was){lnotify();dirty();} }
  function loadExit(){ if(!LEDIT.on)return; LEDIT.on=false;lnotify();dirty(); }
  // (12 Dec, checker: on a phone the bar covered the foot being edited) the edited foot, its force's number and its pad's corners are brought clear of a band
  // over the 3D (the bar's rectangle, page pixels): the view pans up or down by what is needed, the shorter way; never while a drag is going on
  function loadReveal(rect){
    var c=lcase(),i=LEDIT.foot;if(!c || !LEDIT.on || GD || !rect || !footShown(c,i))return 0;
    var A=appliedLoads(c),q=A.find(function(a){return a.foot===i;}),t=toScreen(q?q.at:padOf(c,i).at),s=q?toScreen(loadTip(q.at,q.force)):null;if(!t)return 0;
    var lay=padLayout(c,i,A),spots=lay && lay.cs?lay.spots:[],big=lcoarse();          // (its corners' handles as drawn, and room for the pad's size under the lowest: drawn elsewhere, it keeps clear of the bar by itself)
    var ys=[t[1]-20,t[1]+20].concat(s?[s[1]-26]:[]).concat(spots.map(function(p){return p[1]+16;})).concat(spots.length?[Math.max.apply(null,spots.map(function(p){return p[1];}))+(big?40:30)]:[]);
    var r=cv.getBoundingClientRect(),top=rect.top-r.top-6,bottom=rect.bottom-r.top+6,lo=Math.min.apply(null,ys),hi=Math.max.apply(null,ys);
    if(hi<=top || lo>=bottom)return 0;
    var dy=(top+bottom)/2>cv.clientHeight/2?-(hi-top):bottom-lo;          // (a bar at the bottom: the foot goes up above it; at the top: down below it)
    land();pan(0,dy);dirty();return dy;
  }
  function loadReset(){ var c=lcase();if(!c)return; var before=loadsSnap(),all=lstore();delete all[c.id];lstore(all);delete LE[c.id];caseMaps();loadsSync();lnotify();dirty();loadsRecord(before,'Reset the forces'); }
  function deckPoint(m){                                             // the screen point on the decks' top plane (y = the deck's top), in mm
    var r=screenRay(m[0],m[1]);if(!r || Math.abs(r.d[1])<1e-6)return null;
    var t=(LDS.YT-r.o[1])/r.d[1];return t>0?[r.o[0]+t*r.d[0],LDS.YT,r.o[2]+t*r.d[2]]:null;
  }
  function loadGrab(k,i,corner,m0){                                  // a press on a force, its pad or a corner: that foot is the one edited (the bar shows)
    var c=lcase(),f=c && footShown(c,i) && ledit(c).feet[i],p=f && deckPoint(m0);if(!p)return null;
    loadSelect(i);var sg=PADC[corner]||[1,1];
    return {k:k,i:i,corner:corner,p0:p,x0:f.x,z0:f.z,l0:f.l,w0:f.w,sx:sg[0],sz:sg[1],m0:m0.slice(),moved:false};
  }
  function loadDrag(G,m,coarse){
    var p=deckPoint(m),c=lcase();if(!p || !c)return;
    if(!G.moved && Math.hypot(m[0]-G.m0[0],m[1]-G.m0[1])<3)return;          // (a click is no drag)
    G.moved=true;var st=coarse?10:1,snap=function(v){return Math.round(v/st)*st;};
    if(G.k==='f')setFoot(G.i,{x:snap(G.x0+p[0]-G.p0[0]),z:snap(G.z0+p[2]-G.p0[2])});
    else setFoot(G.i,{l:snap(G.l0+2*G.sx*(p[0]-G.p0[0])),w:snap(G.w0+2*G.sz*(p[2]-G.p0[2]))});          // (by how far the corner moved: a handle set off from its corner never jumps)
  }
  function loadState(){
    var c=lcase();if(!c)return {on:false,foot:0,case:null,feet:[],edited:false,moved:false};
    var edited=editedLoads(c),v=viewRun(c);
    // (13 Dec) moved: a force or a patch moved since
    // the loads shown (the case's own, a named run's) or running; the bar over the 3D shows only then (load-edit.js), and goes when Cmd+Z takes the move back
    return {on:LEDIT.on,foot:LEDIT.foot,case:{id:c.id,name:scenarioNames[c.id]||lshort(c),half:c.half},edited:edited,shown:v?v.run:'',moved:edited && !v && !ledit(c).going,
      feet:ledit(c).feet.map(function(f,i){return {x:f.x,z:f.z,f:f.f,l:f.l,w:f.w,half:c.feet[i].half,moved:footMoved(c,i),shown:footShown(c,i)};})};
  }
  // (13 Dec) each change of the forces (a drag,
  // a number typed in the bar, RESET) is one step of the 3D view's undo (historyAction): the scenario's feet as they were, and the named run they showed
  function loadsSnap(){ var c=lcase();if(!c)return null; var e=ledit(c); return {id:c.id,feet:e.feet.map(function(f){return {x:f.x,z:f.z,f:f.f,l:f.l,w:f.w};}),run:e.run||'',going:e.going||'',goingName:e.goingName||''}; }
  function loadsRecord(before,label){
    var after=loadsSnap();if(!before || !after || before.id!==after.id || JSON.stringify(before)===JSON.stringify(after))return;
    viewUndo.push({kind:'loads',id:after.id,before:before,after:after,label:label});
    if(viewUndo.length>100)viewUndo.shift();
    viewRedo.length=0;historyCommands?.sync();
  }
  function loadsRestore(s){
    var c=lcase();if(!c || c.id!==s.id)return;
    var e=LE[c.id]={feet:s.feet.map(function(f){return Object.assign({},f);}),run:s.run,going:s.going,goingName:s.goingName};
    if(e.going && NRUNS[e.going]){e.run=e.going;e.going='';}          // (the run started from these loads has ended since: it is shown, as runsFetch does)
    lkeep(c);caseMaps();loadsSync();lnotify();dirty();
  }
  function loadSolver(){                                             // the feet as compute.py and fea8.py take them (only when they differ from the case's own)
    var c=lcase();if(!c || !editedLoads(c))return null;
    return ledit(c).feet.map(function(f){return {x:f.x,z:f.z,kN:+(f.f/1000).toFixed(3),l:f.l,w:f.w};});
  }
  function loadWords(){                                              // the same, in words, for a request in the chat
    var c=lcase();if(!c)return '';
    return ledit(c).feet.map(function(f,i){return 'foot '+(i+1)+' ('+c.feet[i].half+') x '+Math.round(f.x)+' z '+Math.round(f.z)+' mm, '+(f.f/1000).toFixed(2)+' kN, pad '+Math.round(f.l)+' x '+Math.round(f.w)+' mm';}).join('; ');
  }
  function lshort(q) { return q.name.replace(/^LC\d\s*/, '').replace(/ \((rear|front) half\)$/, ''); }
  var scenarioNames={LC1:'Ride over a bump',LC2:'Push from the side',LC5:'Push from the other side',LC3_rear:'Brake over a bump',LC3_front:'Strike a curb',LC4_rear:'Stand toward the rear',LC4_front:'Stand toward the front',LC6:'Twist, front foot right',LC7:'Twist, front foot left'};
  // ---------------- (12 Dec) the scenario's RESULTS: its own (the published runs: R.runs, build8.py case_rows) or one of its NAMED runs (RUN THIS CASE: compute.py,
  // GET /api/compute/runs and /map), one shown at a time: its loads on the model, its map in the colours, each half's least margin, pass or fail and where ----------------
  var NRUNS = {}, NRUNQ = 0, HALF_T = { front: 'Front', rear: 'Rear', plain: 'Rear' };          // (the rear plates chosen on Design: the plain ones are still the rear half)
  function pageId(name,k){ var m=/^(LC\d+)/.exec(name||''); return m ? (m[1]==='LC3' || m[1]==='LC4' ? m[1]+(k==='front'?'_front':'_rear') : m[1]) : null; }          // (study/case_maps.py page_id)
  function viewRun(c){ var e=ledit(c),v=e.run && NRUNS[e.run]; return v && v.case_id===c.id ? v : null; }
  function ownRows(c){                                               // the case's own published cases on each half: [case, passed, least margin, part]
    return caseRuns(c).map(function(k){
      var r=R.runs[k]||{},rows=(r.cases && r.cases.length?r.cases:r.ocases)||[];
      return {k:k,rows:(r.caseNames||[]).map(function(nm,i){return pageId(nm,k)===c.id?rows[i]:null;}).filter(Boolean),note:r.ok?'':oldWhy(r.why)};
    });
  }
  function oldWhy(w){ return !w || /^not run/.test(w) ? 'Not tested yet' : /^only/.test(w) ? 'Only partly tested' : /fingerprints/.test(w) ? 'Not checked on this design yet' : 'Tested on an older design'; }          // (build8.py's reason, in plain words)
  // (13 Dec: text anyone can understand) each half: how strong it is against what it needs
  // (1.00× is just enough: the least of the scenario's cases), PASS or FAIL, and its weakest part (a click selects it)
  function halfRow(q){
    var rows=q.rows.filter(function(x){return x && x[2]!=null;});
    if(!rows.length)return '<tr><th scope="row">'+esc(HALF_T[q.k]||q.k)+'</th><td class="na" colspan="3">'+esc(q.sim?'Simulated: no results':q.note||'No result')+'</td></tr>';
    var w=rows.reduce(function(a,x){return x[2]<a[2]?x:a;},rows[0]),ok=rows.every(function(x){return x[1];}),p=byId[w[3]],part=p?labelOf(p):w[3],cls=(ok?'ok':'bad')+(q.note?' old':'');
    return '<tr'+(q.note?' title="'+esc(q.note)+'"':'')+'><th scope="row">'+esc(HALF_T[q.k]||q.k)+'</th><td class="'+cls+'">'+(+w[2]).toFixed(2)+'×</td><td class="'+cls+'">'+(ok?'PASS':'FAIL')+'</td><td>'+
      (w[3]?'<button type="button" class="lk" data-an-part="'+esc(w[3])+'" title="'+esc(part)+'">'+esc(part)+'</button>':'')+'</td></tr>';
  }
  // (13 Dec) the scenario's own named runs only
  // (RUN THIS CASE), newest first: its name, when it ended and where it ran, how it ended; the original forces first
  function ldate(t){ if(!t)return ''; var d=new Date(t*1000),p=function(n){return (n<10?'0':'')+n;}; return 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')[d.getMonth()]+' '+d.getDate()+' '+p(d.getHours())+':'+p(d.getMinutes()); }
  function caseName(id){ var q=LDS.cases.filter(function(x){return x.id===id;})[0]; return scenarioNames[id]||(q?lshort(q):id); }
  function runRow(r,v){
    var S=r.summary||{},H=S.halves||{},ks=Object.keys(H),when=[ldate(r.t1||r.t0),r.target_name||''].filter(Boolean).join(' · ');
    var how=r.state!=='done'?r.state||'ended':S.mock?'simulated':ks.some(function(k){return H[k].margin!=null;})?(ks.every(function(k){return H[k].ok;})?'pass':'fail'):'no results';
    return '<button type="button" class="an-run" data-run="'+esc(r.run)+'" aria-pressed="'+(v===r)+'" title="'+esc(r.name+' · '+when+' · '+how)+'"><b>'+esc(r.name)+'</b><small>'+esc(when)+'</small><small>'+esc(how)+'</small></button>';
  }
  function resultsHTML(c){
    var v=viewRun(c),mine=Object.keys(NRUNS).map(function(k){return NRUNS[k];}).filter(function(r){return r.case_id===c.id;}).sort(function(a,b){return (b.t1||0)-(a.t1||0);}),h='';
    if(mine.length)h+='<div class="an-runs" role="group" aria-label="Results shown"><button type="button" class="an-run" data-run="" aria-pressed="'+!v+'"><b>Original forces</b></button>'+mine.map(function(r){return runRow(r,v);}).join('')+'</div>';
    if(!v && editedLoads(c))h+='<p class="an-src" id="an-src">'+esc('These results are for the original forces: the moved ones are '+(goingSay(c)||'not tested yet')+'.')+'</p>';
    var halves=v?Object.keys((v.summary||{}).halves||{}).filter(function(k){return caseRuns(c).indexOf(k)>=0;}).map(function(k){return {k:k,rows:v.summary.halves[k].cases||[],sim:!!v.summary.mock,note:''};}):ownRows(c);
    if(v && !v.summary)h+='<p class="an-says">'+esc(v.state==='done'?'Its results could not be read.':'This test '+(v.state==='stopped'?'was stopped':'failed')+' before it ended.')+'</p>';
    else h+='<table class="an-res" aria-label="'+esc((v?v.name:caseName(c.id))+': each half')+'"><thead><tr><th scope="col">Half</th><th scope="col">Strength</th><th scope="col">Result</th><th scope="col">Weakest part</th></tr></thead><tbody>'+halves.map(halfRow).join('')+'</tbody></table>';
    var A=v && v.summary && v.summary.agree;
    if(A && !A.ok)h+='<p class="an-says bad">The front and rear halves do not match at the hinge: ask the agent to test it again.</p>';
    return h;
  }
  function resultsSync(){ var c=lcase(),r=$('an-result');if(!c || !r)return; var x=resultsHTML(c);if(r._h!==x){r._h=x;r.innerHTML=x;} }
  function runsFetch(){                                              // the named runs that have ended (every scenario's: each shows its own)
    var c=lcase();if(!c || !/^https?:$/.test(location.protocol))return;
    var n=++NRUNQ;
    fetch('/api/compute/runs',{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).then(function(j){
      if(n!==NRUNQ || !j)return; var V2={};(j.runs||[]).forEach(function(r){if(r.case_id)V2[r.run]=r;});
      NRUNS=V2;c=lcase();if(!c)return;var e=ledit(c);if(e.going && NRUNS[e.going]){e.run=e.going;e.going='';lkeep(c);}          // (the run started from these loads has ended: it is shown)
      else if(e.run && !NRUNS[e.run]){e.run='';lkeep(c);}
      caseMaps();resultsSync();loadsSync();lnotify();
    }).catch(function(){ /* no list: its own results only */ });
  }
  // (ANA2, checker: 'Its own loads' dropped moved loads that never ran, without a word) loads moved on the model and not run yet are asked about first
  function unrun(c){ var e=ledit(c); return editedLoads(c) && !viewRun(c) && !e.going; }
  function showRun(id,sure,from){                                    // a named run's loads on the model and its map in the colours; '' the case's own
    var c=lcase(),v=id && NRUNS[id],t=v?LDS.cases.filter(function(q){return q.id===v.case_id;})[0]:c;if(!c || !t)return;
    if(!sure && unrun(t) && window.BoardDialogs){
      BoardDialogs.confirm('Drop the moved loads?',{detail:'The loads moved on '+caseName(t.id)+' have not been run. '+(v?'“'+v.name+'” shows its own loads instead.':'The case’s own loads come back.')+' To keep them, run them with RUN THIS CASE first.',
        ok:'Drop them',cancel:'Keep them',origin:from||undefined}).then(function(yes){if(yes)showRun(id,true,from);});
      return;
    }
    if(t.id!==c.id){LC=t.id;loadsOpen();c=t;}          // (a run of another scenario: that scenario, then the run)
    if(!v)loadReset();
    else{
      var mine=Array.isArray(v.feet) && v.feet.length===c.feet.length,before=loadsSnap();
      LE[c.id]={feet:c.feet.map(function(f,i){var s=lpad0(f),q=mine?v.feet[i]:null;return q?{x:+q.x,z:+q.z,f:+q.kN*1000,l:+q.l,w:+q.w}:{x:f.x,z:f.z,f:-f.F[1],l:s[0],w:s[1]};}),run:v.run};
      lkeep(c);LEDIT.on=false;loadsSync();lnotify();dirty();loadsRecord(before,'Show '+v.name);
    }
    caseMaps();resultsSync();
    var b=$('ws-loads').querySelector('[data-run="'+CSS.escape(id||'')+'"]');if(b)b.focus({preventScroll:true});
  }
  function loadRan(run,name){                                        // (RUN THIS CASE started a run of these loads: shown by itself once it has ended)
    var c=lcase();if(!c || !run)return; var e=ledit(c); e.going=String(run);e.goingName=String(name||'');lkeep(c);loadsSync();lnotify();
  }
  function goingSay(c){ var e=ledit(c);return e.going?'running as “'+(e.goingName||'a named run')+'”':''; }
  function fieldStatus(){
    var c=lcase();if(!c)return '';
    var v=viewRun(c),nm=scenarioNames[c.id]||lshort(c),half=function(L){return L.map(function(k){return k==='plain'?'rear':k;}).join(' + ');};
    if(v){var got=caseRuns(c).filter(k=>CM.run===v.run && CM.maps[k]);return CM.run!==v.run || CM.pending?'Loading '+v.name+'…':got.length?v.name+' · '+half(got)+(v.mock?' · simulated':''):v.name+' · no map';}
    if(editedLoads(c))return 'Moved loads · '+(goingSay(c)||'not run yet');
    if(!LDS.analysis || !/^https?:$/.test(location.protocol))return 'Case field unavailable';
    if(CM.id!==c.id || CM.pending || CM.run)return 'Loading case field…';
    var shown=caseRuns(c).filter(k=>CM.maps[k]);
    if(!shown.length)return 'Case field unavailable';
    return nm+' · '+half(shown)+(shown.length<caseRuns(c).length?' · partial':'');
  }
  // (13 Dec: a simple Analysis tab, only text anyone can understand, nothing more than needed) the left panel: the scenario to choose and one line on
  // moving its forces on the model (12 Dec: that the arrows can be grabbed, made obvious), then its RESULTS: a test running now, each half's result and
  // its weakest part, a warning only when the colours are not this scenario's. The model shows the forces and their sizes, the bar over the 3D their
  // numbers: no sketch, no forces table, no key
  function loadsHTML() {
    if(!LDS)return casesHTML();
    var c=lcase(),options=LDS.cases.map(function(q){return '<option value="'+esc(q.id)+'"'+(q.id===LC?' selected':'')+'>'+esc(scenarioNames[q.id]||lshort(q))+'</option>';}).join('');
    var h='<section class="an-sec" aria-labelledby="an-h-scenario"><label class="an-h" id="an-h-scenario" for="load-case">Scenario</label><select id="load-case">'+options+'</select>';
    if(!c)return h+'</section>';
    h+='<p class="load-hint" id="load-hint">Drag an orange arrow on the model to move it, or a corner of its patch to resize it.</p></section>';
    return h+'<section class="an-sec" aria-labelledby="an-h-results"><h3 class="an-h" id="an-h-results">Results</h3><div id="stress-live" class="stress-live">'+(window.BoardWork&&BoardWork.stressLive?BoardWork.stressLive():'')+'</div><div id="an-result">'+resultsHTML(c)+'</div><p class="map-warn" id="ltag" role="status"'+(mapWarn()?'':' hidden')+'>'+esc(mapWarn())+'</p></section>';
  }
  function mapWarn(){                                                // the colours shown are not the selected scenario's current result: why, in a few words ('' when they are)
    var c=lcase();if(!c)return '';
    var v=viewRun(c);
    if(v)return !(v.maps||[]).length?'This test has no colours'+(v.state!=='done'?': it '+v.state:''):CM.run===v.run && !CM.pending && !caseRuns(c).some(k=>CM.maps[k])?'This test’s colours could not be loaded':'';
    if(editedLoads(c))return '';          // (moved forces: the line above the results says so)
    if(!LDS.analysis || !/^https?:$/.test(location.protocol))return 'The colours show the worst scenario, not this one';
    if(CM.id!==c.id || CM.pending || CM.run)return 'Loading the colours…';
    var rs=caseRuns(c),shown=rs.filter(k=>CM.maps[k]),old=shown.filter(k=>R.runs[k] && ((R.runs[k].old||[]).length || /^run /.test(R.runs[k].why||'')));
    if(!shown.length)return 'The colours show the worst scenario, not this one';
    if(old.length)return 'The colours are from an older design';
    return shown.length<rs.length?'Only the '+shown.map(k=>k==='plain'?'rear':k).join(' and ')+' half has colours for this scenario':'';
  }
  function ltagSync(){var t=$('ltag');if(!t)return;var w=mapWarn();if(t.textContent!==w)t.textContent=w;t.hidden=!w;}
  function loadsSync() {                                             // (the results and the colours' warning follow the forces as edited)
    if (!lcase() || !$('an-result')) return;
    ltagSync();legend();resultsSync();dirty();
  }
  function loadsOpen() { if (!LC && LDS) LC = LDS.cases[0].id; LEDIT.on=false; setX(0);st.steer=MV.steer=0;updatePose(); $('ws-loads').innerHTML = loadsHTML(); loadsSync(); frameLoads(); caseMaps(); legend(); lnotify(); runsFetch(); }
  // Each case loads only its verified fields (or the named run's shown). A half without results stays neutral.
  var CM = { key: '', id: '', run: '', maps: {} };
  function caseRuns(c) { var r = REAR === 'plain' ? 'plain' : 'rear'; return c.half === 'front' ? ['front'] : c.half === 'rear' ? [r] : ['front', r]; }
  function caseMaps(){
    var c=lcase();if(!c)return;
    var v=viewRun(c),rs=caseRuns(c),key=c.id+'|'+rs.join(',')+'|'+(v?v.run:'');if(CM.key===key && !CM.failed)return;
    Object.values(CM.maps).forEach(map=>Object.values(map).forEach(g=>[g.vb,g.nb,g.sb].forEach(b=>gl.deleteBuffer(b))));
    var batch=CM={key:key,id:c.id,run:v?v.run:'',maps:{},pending:0,failed:false};
    for(let run of rs){
      let url='';
      if(v){if((v.maps||[]).indexOf(run)>=0)url='/api/compute/map?run='+encodeURIComponent(v.run)+'&half='+run+'&qs='+QS;}          // (12 Dec: a named run's own map of this half)
      else{let digest=LDS.analysis?.runs[run]?.[c.id]?.digest;if(digest)url='/api/casemap?half='+run+'&case='+encodeURIComponent(c.id)+'&qs='+QS+'&digest='+digest;}
      if(!url || !/^https?:$/.test(location.protocol))continue;
      batch.pending++;
      fetch(url)
        .then(r=>r.status===200?r.arrayBuffer():null).then(b=>{
          if(CM!==batch)return;
          if(!b)throw Error('Missing case field');
          var n=new DataView(b).getUint32(0,true),header=JSON.parse(new TextDecoder().decode(new Uint8Array(b,4,n))),blob=b.slice(4+n),map={};
          header.forEach(rec=>{var g=gpuStress(rec,blob);if(g)map[rec.part]=g;});
          if(!Object.keys(map).length)throw Error('Empty case field');batch.maps[run]=map;
        }).catch(()=>{batch.failed=true;}).finally(()=>{
          batch.pending--;if(CM!==batch)return;
          ltagSync();legend();dirty();
        });
    }
    ltagSync();dirty();
  }
  $('ws-loads').addEventListener('change',function(e){if(e.target.id==='load-case'){LC=e.target.value;loadsOpen();$('load-case').focus();}});
  var LTYPED=null;          // (13 Dec) a number typed in the force bar (load-edit.js): one change of Cmd+Z, from the field's focus to its change
  document.addEventListener('focusin',function(e){if(e.target.closest && e.target.closest('#le-bar [data-le]'))LTYPED=loadsSnap();});
  document.addEventListener('change',function(e){if(LTYPED && e.target.closest && e.target.closest('#le-bar [data-le]')){loadsRecord(LTYPED,'Type a force number');LTYPED=loadsSnap();}});
  $('ws-loads').addEventListener('click', function (e) {
    var b = e.target.closest('[data-lc]'); if (b) { LC = b.getAttribute('data-lc'); LEDIT.on=false; $('ws-loads').innerHTML = loadsHTML(); loadsSync(); caseMaps(); legend(); lnotify(); runsFetch(); return; }
    b = e.target.closest('[data-run]'); if (b) { showRun(b.getAttribute('data-run'), false, b); return; }
    b = e.target.closest('[data-an-part]'); if (b && byId[b.getAttribute('data-an-part')]) { chooseParts([byId[b.getAttribute('data-an-part')]], 'replace'); return; }
  });
  window.BoardLoads = { open: loadsOpen, close: function () { loadExit(); dirty(); }, cases: function () { return LDS ? LDS.cases.map(function (c) { return c.id; }) : []; }, pick: function (id) { LC = id; loadsOpen(); }, edit: function () { var c = lcase(); return c ? ledit(c) : null; },
    current: function () { var c = lcase(); return c ? { id: c.id, name: scenarioNames[c.id] || lshort(c), runs: caseRuns(c), moved: editedLoads(c) } : null; },          // (11 Dec: the stress run's dialog, compute.js)
    // (12 Dec) the forces moved on the model (load-edit.js: the bar, the chat's request; compute.js: the named run); the named runs of the scenario (runs, show, refresh)
    state: loadState, select: loadSelect, set: setFoot, reset: loadReset, exit: loadExit, solver: loadSolver, words: loadWords, reveal: loadReveal,
    runs: function () { var c = lcase(); return c ? Object.keys(NRUNS).map(function (k) { return NRUNS[k]; }).filter(function (r) { return r.case_id === c.id; }) : []; }, show: showRun, refresh: runsFetch, ran: loadRan,
    shown: function () { var c = lcase(), v = c && viewRun(c); return v ? v.run : ''; } };

  const nativeBase=PROJECT_PATH+'history';
  let modelRevision=PROJECT?.revision || DATA.assembly?.projectRevision;
  let rail=null,railPlayer=null,railOpen=false,railIndex=0,railList=null,railPart=null;
  let railDismissed=false,railFocused=false,revisionTrack,revisionVisit,trackGroup=null,railActions=null,railVisited=null,railPosition=0,revState=null,revRequest=null;
  let railBody=null,railOriginal=null,railGpu=null,railZero=false,railView=null,railSelect=null;
  function showFeatureGeometry(mesh){
    if(railBody && railOriginal)railBody.g=railOriginal;
    if(railGpu){for(const b of [railGpu.vb,railGpu.nb,railGpu.ib])gl.deleteBuffer(b);railGpu=null;}
    railZero=false;
    if(railBody && mesh){
      if(!mesh.f.length)railZero=true;
      else{
        const nv=mesh.v.length,big=nv>65535,nt=mesh.f.length;
        const align=n=>(n+3)&~3,normalOffset=align(nv*6),indexOffset=normalOffset+align(nv*3);
        const buf=new ArrayBuffer(indexOffset+align(nt*3*(big?4:2)));
        const pv=new Int16Array(buf,0,nv*3),norm=new Int8Array(buf,normalOffset,nv*3),sum=new Float64Array(nv*3);
        const ix=big?new Uint32Array(buf,indexOffset,nt*3):new Uint16Array(buf,indexOffset,nt*3);
        mesh.v.forEach((v,i)=>v.forEach((n,j)=>{const q=Math.round(n/QS);if(Math.abs(q)>32767)throw Error('Feature outside the assembly view range');pv[i*3+j]=q;}));
        mesh.f.forEach((face,i)=>{
          const [a,b,c]=face.map(j=>mesh.v[j]),normal=cross(sub(b,a),sub(c,a));ix.set(face,3*i);
          for(const j of face)for(let k=0;k<3;k++)sum[3*j+k]+=normal[k];
        });
        for(let i=0;i<sum.length;i+=3){const m=Math.hypot(sum[i],sum[i+1],sum[i+2])||1;for(let j=0;j<3;j++)norm[i+j]=Math.round(127*sum[i+j]/m);}
        railGpu=gpuMesh({off:0,nv,nt,big,ne:0,nep:0},buf);
        if(!railGpu)throw Error('This viewer cannot draw this feature preview');
        railBody.g=railGpu;
      }
    }
    dirty();
  }
  async function railGet(path){
    const res=await fetch(nativeBase+'/'+path);
    if(!res.ok)throw Error('Feature history unavailable');
    return res.json();
  }
  function railOptions(){
    railSelect.replaceChildren(new Option('Choose component',''));
    for(const c of railList.parts.filter(c=>byId[c.id] && !offVariant(byId[c.id])))railSelect.add(new Option(c.name,c.id));
  }
  async function railChoose(id,focus){
    const stamp=++railIndex;railPlayer.cancel();railBody=railOriginal=railPart=null;rail.set([],0);railActs();
    if(!railList.parts.some(c=>c.id===id) || !byId[id]){
      railSelect.value='';rail.status(id?'No recorded features for this component':'Select a component to see its features');railFocused=false;return;
    }
    railSelect.value=id;rail.status('Loading features…');
    try{
      const data=await railGet('timeline?'+new URLSearchParams({rev:railList.revision,part:id}));
      if(stamp!==railIndex||!railOpen)return;
      railPart=data;railBody=byId[id];railOriginal=railBody.g;railPosition=data.tip;
      rail.set(CADTimeline.features(PROJECT_ID,data.revision,data),data.tip);
      if(focus)focusRailBody();
      railActs();
      if(railAnchor){const k=data.features.findIndex(f=>f.id===railAnchor);railAnchor='';if(k>=0)rail.visit(k+1);else rail.status('That feature is not in this revision');}
      else if(olderBoard(data.revision))rail.visit(data.tip);          // (round 2: the board at another revision than its 3D: show this component as it was then)
    }catch(e){if(stamp===railIndex)rail.status(e.message);}
  }
  function focusRailBody(){
    if(!railView)railView=viewpoint();railFocused=true;
    setDisp('shaded');XR=railBody;XRS=false;XSET=null;delete HID[railBody.id];fitView([railBody]);paint();paintTree();hiddenHud();viewChanged();dirty();
  }
  async function openFeatureRail(auto=false){
    if(railOpen || WS!=='design')return;          // (14 Dec: no Drawings workspace)
    railOpen=true;railDismissed=false;railView=null;railFocused=false;railList=null;$('feature-dock').hidden=false;$('feature-launch').hidden=true;
    if(!rail){
      rail=CADTimeline.mount($('feature-dock'),{
        visit:(i,item)=>{
          if(item.revision!=null){
            railVisited=item.revision;
            if(PROJECT){clearTimeout(revisionVisit);revisionVisit=setTimeout(()=>openProjectPosition(item.revision),180);}
            else boardRev=item.revision;          // (round 2: the board's page draws its published model; its timeline reads the visited revision: the Features track, the sheet, Restore, Open in 3D)
            railActs();
            return;
          }
          railPosition=i;railActs();
          if(railPart){if(!railFocused)focusRailBody();railPlayer.request(railPart.revision,railPart,i,item.label,olderBoard(railPart.revision));}
        },
        chat:ref=>window.BoardWork?.attachFeature(ref)
      });
      new ResizeObserver(entries=>{
        $('view').style.setProperty('--features-h',Math.ceil(entries[0].target.getBoundingClientRect().height)+'px');refitScene();
      }).observe(rail.root);
      enableHistory();rail.root.querySelector('.tl-tools strong').after(historyCommands.root);historyCommands.sync();
      railPlayer=CADTimeline.playback(nativeBase,showFeatureGeometry,t=>rail.status(t));
      railSelect=document.createElement('select');railSelect.setAttribute('aria-label','Timeline component');
      railSelect.onchange=()=>{const p=byId[railSelect.value];if(!p)return;if(SELP!==p)select(p);else if(trackKind()==='features')railChoose(p.id,false);else openSelectedTrack();};
      // (10 Dec, layout) ONE timeline, three tracks: the project's revisions (who, what, when; restore), the revisions that changed the selected
      // component, and that component's features (preview each step; edit them, roll back, add one). It replaced the separate CAD history page.
      revisionTrack=document.createElement('select');          // (the track's value; the buttons below show it)
      for(const [v,l] of TRACKS)revisionTrack.add(new Option(l,v));
      revisionTrack.value=PROJECT?'revisions':'features';
      if(HASH.timeline && TRACK_OF[HASH.timeline])revisionTrack.value=TRACK_OF[HASH.timeline];
      revisionTrack.onchange=()=>openSelectedTrack();
      trackGroup=document.createElement('span');trackGroup.className='tl-tracks';trackGroup.setAttribute('role','group');trackGroup.setAttribute('aria-label','Timeline track');
      for(const [v,l,tip] of TRACKS){const b=document.createElement('button');b.type='button';b.dataset.track=v;b.textContent=l;b.title=tip;b.onclick=()=>{if(revisionTrack.value!==v){revisionTrack.value=v;openSelectedTrack();}};trackGroup.append(b);}
      rail.options.append(trackGroup,railSelect);
      railActions=document.createElement('span');railActions.className='tl-acts';rail.root.querySelector('.tl-label').after(railActions);
      const close=document.createElement('button');close.type='button';close.textContent='×';close.title='Close timeline';close.setAttribute('aria-label',close.title);rail.root.querySelector('.tl-tools').append(close);close.onclick=()=>{railDismissed=true;closeFeatureRail();};
    }
    syncTrackButtons();
    if(trackKind()!=='features'){openSelectedTrack();return;}
    await loadProjectFeatures(auto);
  }
  const TRACKS=[['revisions','Project','Every revision of the project: who changed what, when'],['component','Component','The revisions that changed the selected component'],['features','Features','The selected component\'s features, step by step']];
  const TRACK_OF={project:'revisions',revisions:'revisions',component:'component',features:'features'};
  function trackKind(){return revisionTrack?.value || (PROJECT?'revisions':'features');}
  function syncTrackButtons(){
    if(!trackGroup)return;const kind=trackKind();
    for(const b of trackGroup.children)b.setAttribute('aria-pressed',String(b.dataset.track===kind));
    railSelect.hidden=kind==='revisions';
  }
  async function loadProjectFeatures(auto=true){
    const token=++railIndex;rail.set([],0);rail.status('Loading features…');
    if(!PROJECT && railTrev!=null){boardRev=railTrev;railTrev=null;}          // (an old link to a board revision's feature: that revision's features)
    try{
      const revision=PROJECT?.revision || boardRev || DATA.assembly?.projectRevision;
      const list=await railGet('timeline?'+new URLSearchParams(revision?{rev:revision}:{design:R.design,signature:DATA.assembly?.cadSignature||''}));
      if(!PROJECT){await revisionRows();if(boardShown==null)boardShown=boardRev?await workspaceRevision().catch(()=>null):list.revision;}          // (the board: its head and the revision its 3D draws)
      if(!railOpen || token!==railIndex)return;
      railList=list;if(!olderBoard(list.revision))modelRevision=list.revision;railOptions();paint();await railChoose(SELP?.id||'',false);
    }catch(e){if(railOpen && token===railIndex)rail.status(e.message);}
  }
  function closeFeatureRail(){
    if(!railOpen)return;railOpen=false;railIndex++;clearTimeout(revisionVisit);railPlayer.cancel();railList=railPart=railBody=railOriginal=null;railFocused=false;
    $('feature-dock').hidden=true;$('feature-launch').hidden=false;
    const saved=railView;railView=null;if(saved)setViewpoint(saved);
  }
  $('feature-launch').onclick=openFeatureRail;

  function projectElement(tag, value, css){
    const node=document.createElement(tag);if(value)node.textContent=value;if(css)node.className=css;return node;
  }
  let revisionRequest=0, headPoll=null, swapping=false, sceneGeneration=0;
  let followHead=!new URLSearchParams(location.search).has('rev');
  const currentRevisionURL=(revision,pose,pinned)=>{
    const url=new URL(location.href);
    if(pinned)url.searchParams.set('rev',revision);else url.searchParams.delete('rev');
    if(pose==='riding')url.searchParams.delete('pose');else url.searchParams.set('pose',pose);
    return url;
  };
  function localReviewInProgress(){
    return reviewCopies.length || NADJ || MEAS.length || railGpu || railZero || suspendedReview ||
      drag || AS?.playing || document.querySelector('dialog[open]');
  }
  async function pollProjectHead(){
    if(headPoll || document.hidden)return;
    const after=PROJECT.head;
    headPoll=railGet('latest?after='+after);
    try{
      const latest=await headPoll;
      if(latest.revision>PROJECT.head){
        const known=new Set(PROJECT.history.map(r=>r.id));
        for(const row of latest.history)if(!known.has(row.id))PROJECT.history.push(row);
        PROJECT.head=latest.revision;historyCommands?.sync();
        if(!followHead && railOpen && revisionTrack.value==='revisions')openSelectedTrack();
      }
      if(followHead && !swapping && PROJECT.head!==PROJECT.revision && !localReviewInProgress()){
        await showProjectRevision(PROJECT.head,'riding',true);
      }
    }catch{ /* A temporarily offline project keeps its current model and retries. */ }
    finally{headPoll=null;}
  }
  function openProjectPosition(revision, pose=PROJECT.pose){
    if(revision!==PROJECT.revision)pose='riding';
    const pinned=revision!==PROJECT.head;
    if(revision===PROJECT.revision && pose===PROJECT.pose && followHead===!pinned)return;
    showProjectRevision(revision,pose,!pinned,'push');
  }
  async function showProjectRevision(revision,pose,live,navigation){
    const stamp=++revisionRequest;
    swapping=true;
    try{
      const params=new URLSearchParams({rev:revision,pose,format:'scene'});
      const response=await fetch(PROJECT_PATH+'?'+params);
      if(!response.ok)throw Error('Could not load revision '+revision);
      const packet=await response.json(),next=packet.data?.project;
      if(next?.id!==PROJECT_ID || next.revision!==revision || next.pose!==pose)throw Error('CAD revision mismatch');
      const buf=await gunzip(b64ToBytes(packet.mesh));
      if(stamp!==revisionRequest || (!navigation && localReviewInProgress()))return;
      const model=unpackParts(packet.data.parts,buf);
      applyProjectScene(packet.data,buf,model);
      followHead=live;
      if(navigation==='push')history.pushState(null,'',currentRevisionURL(revision,pose,!live));
      // Re-render synchronous artifact links only after every consumer can read the new revision.
      window.BoardWork?.refresh?.();
    }catch(error){
      if(stamp===revisionRequest && railOpen)rail.status(error.message);
    }finally{if(stamp===revisionRequest)swapping=false;historyCommands?.sync();}
  }
  function applyProjectScene(next,buf,model){
    const wasEmpty=!parts.length, camera=camNow(), face=st.view, projection=st.ortho;
    const members=selectedParts.map(p=>p.id),focus=XR?.id,xset=XSET;
    const oldIds=new Set(parts.map(p=>p.id));
    const fitNewParts=!members.length && fittedScene && Math.abs(cam.dist-fittedScene.dist)<.01 &&
      Math.abs(cam.yaw-fittedScene.yaw)<1e-6 && Math.abs(cam.pitch-fittedScene.pitch)<1e-6 &&
      cam.target.every((v,i)=>Math.abs(v-fittedScene.target[i])<.01) && model.some(p=>!oldIds.has(p.id));
    // Stop operations tied to the old geometry before releasing its buffers.
    viewUndo.length=0;viewRedo.length=0;
    sceneGeneration++;railIndex++;railPlayer?.cancel();clearTimeout(revisionVisit);
    railBody=railOriginal=railPart=railList=railView=null;railFocused=false;
    if(AS){AS.playing=false;AS.pass++;dropWiringParts();restoreProjectScene();AS=null;}
    disposeModel(projectGuideModel?.parts || []);projectGuideModel=null;projectGuideRequest=null;projectGuideEmpty=false;
    delete DATA.assembly;assemblyViews.clear();lastPrint=null;
    closeDepth();closeComponentMenu();st.hover=null;HOVT=null;
    suspendedReview=null;restoreReview(null);MEAS=[];
    disposeModel(parts);
    // Keep references held by the console and activity feed valid across revisions.
    if(PROJECT.head>next.project.head){
      next.project.history=PROJECT.history;next.project.head=PROJECT.head;
    }
    Object.assign(PROJECT,next.project);Object.assign(R,next.review);
    K=DATA.kin=next.kin;DATA.parts=next.parts;NB=K.bodies.length;
    SEQ=frames(K.seq);STEER=frames(K.steer);FOLD_END=foldEnd();
    MECH=K.mech;MJ={};MV={};SEQJ=MECH.filter(j=>j.type==='seq').sort((a,b)=>a.frames[0]-b.frames[0]);
    for(const j of MECH){MJ[j.key]=j;MV[j.key]=0;}
    BLOB=buf;QS=next.parts.qs;modelRevision=PROJECT.revision;
    appearanceDocument.revision=PROJECT.revision;appearanceDocument.design=R.design;publishedColors={};
    for(const k of Object.keys(IN))IN[k]=Object.fromEntries((R.runs[k]?.names || []).map(n=>[n,1]));
    parts.splice(0,parts.length,...model);indexParts();
    const present=id=>Object.hasOwn(byId,id);
    for(const flags of [HID,TR,ISO])for(const id of Object.keys(flags))if(!present(id))delete flags[id];
    NISO=Object.keys(ISO).length;
    SELP=null;selectedParts=[];inspectedId='';inspectedHTML='';XR=null;XSET=null;
    st.x=st.u=st.steer=st.spin=0;updatePose();renderKinematics();mechSync();makeTree();buildTree();
    renderProjectControls();
    const remaining=members.filter(present).map(id=>byId[id]);
    select(remaining[0] || null,false,true,remaining);
    XR=byId[focus] || null;XSET=xset && Object.fromEntries(Object.keys(xset).filter(present).map(id=>[id,1]));
    if(XSET && !Object.keys(XSET).length)XSET=null;
    if(!XR)XRS=false;
    if(railOpen)openSelectedTrack();
    clearStudy();
    delete $('ws-loads').dataset.loaded;
    const waiting=$('ws-assembly');waiting.classList.add('waiting');$('as-project-status').hidden=false;
    const needs=$('activity-needs');if(needs){delete needs.dataset.request;needs.replaceChildren();}
    if(WS==='manufacturing')openManufacturing();
    if(WS==='analysis'){openProjectAnalysis();faceLoadsSync();}
    if(WS==='assembly')loadProjectAssembly();
    if(needs&&!needs.hidden&&SIDE.tab==='activity')activityNeeds();
    TW=null;camSet(camera);st.view=face;st.ortho=projection;
    if(wasEmpty || fitNewParts)fitView();
    if(qEl.value && !qRes.hidden)find();
    toolUI();legend();hiddenHud();viewChanged();dirty();
  }
  function openSelectedTrack(){
    railIndex++;railPlayer.cancel();railList=railPart=railBody=railOriginal=null;railFocused=false;
    if(railView){const saved=railView;railView=null;setViewpoint(saved);}
    syncTrackButtons();railActs();
    const kind=trackKind();
    if(kind==='features'){loadProjectFeatures();return;}
    revisionMarks(kind);
  }
  // ---- (10 Dec, layout) the revision tracks: every revision with who, what and when (history/state), or only those that changed one component ----
  const revWhen=t=>t?new Date(t*1000).toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}):'';
  const revLabel=r=>['r'+r.id,r.created?revWhen(r.created):'',r.actor,r.message].filter(Boolean).join(' · ');          // (round 2: who and when first: they never get cut)
  const revItem=r=>r.id?{type:'revision',label:revLabel(r),revision:r.id,head:'r'+r.id,when:revWhen(r.created),who:r.actor,what:r.message}:{type:'revision',label:'r0 · New project',revision:0,head:'r0',what:'New project'};
  // (round 2) the board's page draws its published model, never an older revision: its timeline reads the revision visited on it (boardRev), and a
  // component's features at another revision than the drawn one (boardShown) show that revision's solid
  let boardRev=null,boardShown=DATA.assembly?.projectRevision ?? null;
  const olderBoard=rev=>!PROJECT && boardShown!=null && rev!=null && rev!==boardShown;
  async function revisionRows(){
    const head=PROJECT?PROJECT.head:null;
    if(revState && (!PROJECT || revState.head===head))return revState;
    if(!revRequest)revRequest=railGet('state'+(PROJECT?'?rev='+PROJECT.revision:'')).then(s=>{revState={head:s.head,revision:s.revision,pending:!!s.pendingRelease,rows:s.history.slice().reverse()};return revState;}).finally(()=>{revRequest=null;});
    return revRequest;
  }
  async function revisionMarks(kind){
    const token=++railIndex;rail.set([],0);rail.status('Loading revisions…');
    let state;try{state=await revisionRows();if(!PROJECT && boardShown==null)boardShown=await workspaceRevision().catch(()=>state.revision);}catch(e){if(token===railIndex)rail.status(e.message);return;}          // (a page whose release the history does not know: its head)
    if(!railOpen || token!==railIndex || trackKind()!==kind)return;
    const current=PROJECT?PROJECT.revision:(boardRev ?? boardShown ?? state.revision);
    let rows=state.rows;
    if(kind==='component'){
      componentOptions();
      const p=SELP && !SELP.reviewSource?SELP:byId[railSelect.value];
      if(!p){railSelect.value='';rail.set([],0);rail.status('Select a component to see the revisions that changed it');railActs();return;}
      railSelect.value=p.id;
      const ids=new Set([p.id,p.base,p.instanceOf].filter(Boolean));
      rows=rows.filter(r=>(r.changed||[]).some(k=>ids.has(k)));
      if(!rows.length){rail.set([],0);rail.status('No revision changed '+labelOf(p)+' yet');railActs();return;}
    }else if(PROJECT)rows=[{id:0,message:'New project',actor:'',created:0},...rows];
    const items=rows.map(revItem);
    let headAt=rows.findIndex(r=>r.id===(PROJECT?PROJECT.head:state.head));if(headAt<0)headAt=rows.length-1;          // (a component's track: its latest change is its end)
    let at=rows.findIndex(r=>r.id===current);if(at<0)at=rows.length-1;
    railVisited=rows[at]?.id ?? null;
    rail.set(items,headAt,at);
    if(PROJECT && !PROJECT.history.length && kind==='revisions')rail.status('Create the first component to start the timeline.');
    railActs();
    if(railTrev!=null){const k=rows.findIndex(r=>r.id===railTrev);if(!PROJECT)boardRev=railTrev;railTrev=null;if(k>=0)rail.visit(k);else railActs();}
  }
  function componentOptions(){
    railSelect.replaceChildren(new Option('Choose component',''));
    const seen=new Set();
    for(const p of parts)if(!p.reviewSource && !offVariant(p) && !seen.has(p.id)){seen.add(p.id);railSelect.add(new Option(labelOf(p),p.id));}
  }
  // what the visited step allows: restore an older revision (a new revision, nothing is lost), load the newest published board model, edit the component
  function railActs(){
    if(!railActions)return;railActions.replaceChildren();
    const kind=trackKind(),add=(label,title,fn,primary)=>{const b=document.createElement('button');b.type='button';b.textContent=label;b.title=title;b.className=primary?'tl-act primary':'tl-act';b.onclick=()=>Promise.resolve(fn()).catch(e=>rail.status(e.message));railActions.append(b);return b;};
    const head=PROJECT?PROJECT.head:revState?.head;
    if(kind!=='features'){
      if(kind==='revisions' && railVisited!=null && railVisited!==head && railVisited>0 && (!PROJECT || PROJECT.revision===railVisited))          // (the Project track only: a restore brings back the whole design of that revision)
        add('Restore r'+railVisited,'Make revision '+railVisited+' the current design again: a new revision, nothing is lost',()=>saveChange({restore:railVisited,message:'Restore revision '+railVisited}),true);
      if(olderBoard(railVisited)){          // (round 2) the board at that revision, whole and in 3D: the assembly page built from its saved solids
        const a=document.createElement('a');a.className='tl-act';a.textContent='Open r'+railVisited+' in 3D';a.href=nativeBase+'/guide?rev='+railVisited;
        a.title='The whole board at revision '+railVisited+', built from its saved solids (the first time takes a few minutes)';railActions.append(a);
      }
      if(!PROJECT && kind==='revisions' && head!=null && !DATA.assembly?.projectRevision)          // (round 2: the board adds a component here, where its retired CAD history page had it)
        add('Add component','A new component: a new revision on top of the newest, r'+head,addComponent);
      if(!PROJECT && revState?.pending)add('Load published model','Load the newest published board model into the history',async()=>{
        const r=await fetch(nativeBase+'/import',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':await bomToken()},body:JSON.stringify({base:revState.head})});
        if(!r.ok)throw Error((await r.json()).error || 'Could not load the published model.');revState=null;openSelectedTrack();});
      return;
    }
    if(!railPart)return;
    const editable=PROJECT?PROJECT.revision===PROJECT.head:railPart.revision===head;
    if(olderBoard(railPart.revision)){const chip=document.createElement('span');chip.className='tl-rev';chip.textContent='r'+railPart.revision;chip.title='These features are revision '+railPart.revision+'\'s; the 3D shows this component as it was then';railActions.append(chip);}
    if(editable && railPosition!==railPart.tip && railPart.features.length)
      add('Set end here','Save this step as the end of '+(byId[railPart.id]?labelOf(byId[railPart.id]):railPart.name || railPart.id)+' (a new revision)',()=>saveChange({component:railPart.id,edit:{kind:'tip',tip:railPosition},message:'Set end of '+railPart.id+' to feature '+railPosition}),true);
    add(editable?'Edit':'Features','Its features and their sizes'+(editable?', a new feature, its drawing notes and where it mounts':', its drawing notes and assembly steps at revision '+railPart.revision),()=>componentSheet(railPart.id,railPosition));
  }
  // one write path for the timeline's edits: a new revision on top of the current one, then the page shows it
  async function saveChange(body){
    const base=PROJECT?PROJECT.head:(await revisionRows()).head;
    const r=await fetch(nativeBase+'/change',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':await bomToken()},body:JSON.stringify({base,...body})});
    const result=await r.json();if(!r.ok){if(r.status===409){if(PROJECT)await pollProjectHead();else revState=null;}throw Error(result.error || 'Could not save this change.');}
    revState=null;
    if(PROJECT){ownRevisions.add(result.revision);await showProjectRevision(result.revision,'riding',true,'push');}
    else{boardRev=result.revision;if(railOpen)openSelectedTrack();}          // (round 2, the board: a new working revision; its 3D stays the published model, Open shows the new one)
    if(railOpen && PROJECT)rail.status('Saved revision '+result.revision);
    return result.revision;
  }
  // ---- the component sheet: what the separate CAD history page edited, opened from the timeline (features, sizes, roll back, a new feature,
  // fixed or editable sizes, shared features, drawing notes, where it mounts and how it is held) ----
  const FEATURE_SIZES={hole:{x:10,y:10,diameter:5},boss:{x:0,y:0,diameter:8,height:2,top:true},counterbore:{x:10,y:10,diameter:8,depth:2,top:true},
    chamfer:{face:'top',size:1},fillet:{face:'top',size:1},countersink:{x:10,y:10,diameter:10,depth:2,top:true}};
  const FEATURE_NAMES={hole:'Through hole',boss:'Cylindrical boss',counterbore:'Counterbore',chamfer:'Chamfer',fillet:'Fillet',countersink:'Countersink'};
  let sheetDialog=null;
  async function componentSheet(id,focusIndex){
    const state=PROJECT?null:await revisionRows();          // (round 2: the board's sheet too, at the revision its timeline reads; editable at its head)
    const rev=PROJECT?PROJECT.revision:(railPart?.id===id?railPart.revision:(boardRev ?? boardShown ?? state.head)),data=await railGet('component?'+new URLSearchParams({id,rev}));
    const c=data.component,head=PROJECT?PROJECT.revision===PROJECT.head:rev===state.head,editable=head && c.policy==='parametric' && !c.instanceOf;
    const el=projectElement,d=sheetDialog && sheetDialog.open?sheetDialog:el('dialog',null,'project-sheet component-sheet');
    const keep=d.querySelector('.cs-body')?.scrollTop || 0;
    d.replaceChildren();d.setAttribute('aria-label','Edit '+(c.name || id));sheetDialog=d;
    const top=el('header',null,'cs-head'),close=el('button','×','ib');close.type='button';close.title='Close · Esc';close.setAttribute('aria-label','Close');close.dataset.dialogClose='';
    top.append(el('h3',byId[id]?labelOf(byId[id]):c.name || id),el('small','r'+rev+' · '+(c.policy || '')+(head?'':' · an earlier revision: read only')),close);
    const body=el('div',null,'cs-body'),status=el('p',null,'cs-status');status.setAttribute('role','status');
    const save=async(payload,message)=>{status.textContent='Saving…';try{await saveChange(payload);await componentSheet(id,focusIndex);sheetDialog?.querySelector('.cs-status')&&(sheetDialog.querySelector('.cs-status').textContent=message||'Saved.');}catch(e){status.textContent=e.message;}};
    const edit=(action,message)=>save({component:id,edit:action,message},message);
    // features
    const feats=el('section',null,'cs-sec');feats.append(el('h4','Features'));
    if(c.instanceOf){
      const shared=el('p','Shares the features of '+(byId[c.instanceOf]?labelOf(byId[c.instanceOf]):c.instanceOf)+'. ');feats.append(shared);
      if(head){const b=el('button','Make independent','btn');b.type='button';b.onclick=()=>edit({kind:'independent'},'Make '+id+' independent');shared.append(b);}
    }
    (c.features || []).forEach((f,i)=>{
      const row=el('details',null,'cs-feature');row.dataset.suppressed=String(i>=c.tip);row.open=i===focusIndex-1;
      row.append(el('summary',(i+1)+'. '+f.id+' · '+(FEATURE_NAMES[f.type] || f.type)+(i>=c.tip?' · rolled back':'')));
      for(const [field,value] of Object.entries({...f.dimensions,...f.args})){
        if(field==='rings'){row.append(el('small',value.length+' profile loop'+(value.length===1?'':'s')));continue;}
        if(!editable || typeof value!=='number'){row.append(el('p',field+' · '+(typeof value==='object'?(value.part?[value.part,value.feature,value.parameter].join(' / '):JSON.stringify(value)):value)));continue;}
        const form=el('form',null,'cs-param'),label=el('label',field+' (mm) '),input=el('input');input.type='number';input.step='any';input.required=true;input.value=value;
        const ok=el('button','Save','btn');form.append(label,ok);label.append(input);
        form.onsubmit=e=>{e.preventDefault();edit({kind:'parameter',feature:f.id,field,value:input.valueAsNumber},'Edit '+id+' / '+f.id+' / '+field);};row.append(form);
      }
      for(const key of ['plane','op','of','direction','axis','thread','tool','edges','faces','path'])if(f[key]!==undefined)row.append(el('p',key+' · '+(typeof f[key]==='string'?f[key]:JSON.stringify(f[key]))));
      if(f.source)row.append(el('small','CadQuery script · '+f.source.split('\n').length+' lines · parameters above'));
      if(editable){const b=el('button','Roll back before this feature','btn');b.type='button';b.onclick=()=>edit({kind:'tip',tip:i},'Roll back '+id+' before '+f.id);row.append(b);}
      feats.append(row);
    });
    if(!(c.features || []).length)feats.append(el('p',c.policy==='fixed'?'A fixed component from its supplier or owner: no features to edit.':'Its geometry comes from the source CAD model.','small muted'));
    const tools=el('div',null,'cs-tools');
    if(editable && c.tip<c.features.length){const b=el('button','Rebuild to the last feature','btn');b.type='button';b.onclick=()=>edit({kind:'tip',tip:c.features.length},'Restore all features of '+id);tools.append(b);}
    if(!c.instanceOf && head && c.features?.length && (editable || c.policy==='dimensions fixed')){
      const action=editable?'freeze':'unfreeze',label=editable?'Fix dimensions':'Make dimensions editable';
      const b=el('button',label,'btn');b.type='button';b.onclick=()=>edit({kind:action},label+' · '+id);tools.append(b);
    }
    if(tools.childElementCount)feats.append(tools);
    body.append(feats);
    // a new feature at the end
    if(editable && c.tip===c.features.length){
      const sec=el('section',null,'cs-sec'),form=el('form',null,'project-component-form'),type=el('select'),dims=el('div');
      sec.append(el('h4','Add a feature'));
      for(const [k,n] of Object.entries(FEATURE_NAMES))type.add(new Option(n,k));
      const fill=()=>{dims.replaceChildren();for(const [k,v] of Object.entries(FEATURE_SIZES[type.value])){const l=el('label',k+(typeof v==='number'?' (mm)':''));let input;
        if(k==='face'||k==='top'){input=el('select');for(const o of k==='face'?['top','bottom','left','right','front','back']:['true','false'])input.add(new Option(o,o));if(k==='top')input.value=String(v);}
        else{input=el('input');input.type='number';input.step='any';input.required=true;input.value=v;}
        input.name=k;l.append(input);dims.append(l);}};
      type.onchange=fill;fill();
      const l=el('label','Feature');l.append(type);const ok=el('button','Add feature','btn primary');ok.type='submit';
      form.append(l,dims,ok);
      form.onsubmit=e=>{e.preventDefault();const args=Object.fromEntries([...dims.querySelectorAll('input,select')].map(x=>[x.name,x.tagName==='INPUT'?x.valueAsNumber:x.name==='top'?x.value==='true':x.value]));
        edit({kind:'append',feature:{id:type.value+'-'+(c.features.length+1),type:type.value,args}},'Add '+type.value+' to '+id);};
      sec.append(form);body.append(sec);
    }
    // drawing notes
    if(!c.instanceOf && c.policy==='parametric' && data.hasDrawing && head && !data.publishedDrawing){
      const sec=el('section',null,'cs-sec'),form=el('form',null,'project-component-form'),m=c.manufacturing || {};
      sec.append(el('h4','Drawing notes'));
      for(const [name,label,limit] of [['owner','Document owner',120],['material','Material / grade',160],['process','Manufacturing process',240],['tolerance','Tolerances',500],['finish','Finish',240],['hold','Fabrication hold, if any',240]]){
        const l=el('label',label),input=el('input');input.name=name;input.maxLength=limit;input.value=m[name] || '';l.append(input);form.append(l);}
      const nl=el('label','Notes'),notes=el('textarea');notes.name='notes';notes.rows=3;notes.value=(m.notes || []).join('\n');nl.append(notes);form.append(nl);
      const ok=el('button','Save drawing notes','btn primary');ok.type='submit';form.append(ok);
      form.onsubmit=e=>{e.preventDefault();const next={...m,...Object.fromEntries(new FormData(form))};next.notes=String(next.notes || '').split('\n').map(s=>s.trim()).filter(Boolean);
        save({component:id,definition:{manufacturing:next},message:'Update drawing specifications'});};
      sec.append(form);body.append(sec);
    }
    // where it mounts and how it is held (the assembly's joint)
    const others=parts.filter(p=>p.id!==id && !p.reviewSource && !offVariant(p));
    const asm=el('section',null,'cs-sec');asm.append(el('h4','Assembly'),el('p',c.fit || 'Fit not verified yet','small muted'));
    if(data.drives?.length)asm.append(el('p','Drives '+data.drives.map(k=>byId[k]?labelOf(byId[k]):k).join(', '),'small'));
    if(c.mates?.length)asm.append(el('p','Mates with '+c.mates.map(m=>(byId[m.part]?labelOf(byId[m.part]):m.part)+' ('+(m.role || 'mate')+')').join(', '),'small'));
    // (round 2) its assembly steps, each linked: the published step on this page, or the fitting to review on the page built for this revision
    const moves=c.moves || [],want=KIT+'-'+REAR,variant=moves.some(m=>m.variant===want)?want:moves.some(m=>m.variant==='mine-frame')?'mine-frame':moves[0]?.variant;
    if(moves.length){
      const steps=el('div',null,'cs-moves'),here=rev===(PROJECT?PROJECT.revision:boardShown),draft=!here || !!(DATA.assembly?.projectRevision && !DATA.assembly.archivedPublished);
      for(const m of moves.filter(m=>m.variant===variant)){
        const [kit,rear]=m.variant.split('-'),line=el('p',m.station+' · '+(m.hold?'Held for fit':m.mode)+(m.fromOffset?' · start offset ['+m.fromOffset.map(n=>+Number(n).toFixed(2)).join(', ')+'] mm':'')+' · ','small');
        const a=el('a',(draft?'Review fitting ':'Published step ')+m.section+'.'+m.step);
        a.href=(here?location.pathname+location.search:nativeBase+'/guide?rev='+rev)+'#'+new URLSearchParams({ws:'assembly',kit,rear,chapter:m.section,step:m.step,...(draft?{fromPublished:c.id}:{})});
        if(here)a.onclick=()=>d.close();          // (this page's Assembly: the sheet closes on the way)
        line.append(a);steps.append(line);
      }
      asm.append(el('h4','Assembly steps'),steps);
    }
    if(PROJECT && head && c.policy==='parametric' && others.length){          // (the board's mounting comes from its production model, as on the retired page)
      const form=el('form',null,'project-component-form'),joint=(c.mates || []).find(m=>m.part===c.placement?.parent) || {};
      const row=(label,node)=>{const l=el('label',label);l.append(node);form.append(l);return node;};
      const parent=row('Fits onto',el('select'));for(const p of others)parent.add(new Option(labelOf(p),p.id));if(c.placement?.parent)parent.value=c.placement.parent;
      // a size that follows another component (a reference) stays as it is unless a number is typed over it
      const num=(label,v)=>{const i=el('input');i.type='number';i.step='any';if(typeof v==='number')i.value=v;else if(v && typeof v==='object'){i.placeholder='= '+[v.part,v.feature,v.parameter].filter(Boolean).join(' / ');i.title='Follows '+i.placeholder.slice(2)+': leave empty to keep it';}else i.value=0;return row(label,i);};
      const value=(input,old)=>input.value===''?(old ?? 0):input.valueAsNumber;
      const origin=['X','Y','Z'].map((k,i)=>num('Origin '+k+' (mm)',c.placement?.origin?.[i]));
      const turn=['X','Y','Z'].map((k,i)=>num('Rotation '+k+' (°)',c.placement?.rotation?.[i]));
      const axes=['+Z','-Z','+X','-X','+Y','-Y'],axis=row('Comes from the receiver’s',el('select'));for(const a of axes)axis.add(new Option(a.replace('-','−'),a));
      const ax=joint.axis,ai=ax?ax.findIndex(v=>Math.abs(v)===1):-1;axis.value=ai>=0?(ax[ai]>0?'+':'-')+'XYZ'[ai]:'+Z';
      const hold=row('How it stays in place',el('select'));for(const [v,l] of [['review','Needs review'],['fixed','Self-retaining or fastened'],['held','Held until fastened'],['preload','Slides onto a fastener first']])hold.add(new Option(l,v));hold.value=joint.retention || 'review';
      // held until fastened: what holds it and how; the driver's access to its fastener (the old page's joint form, field for field)
      const retainer=row('Retaining component',el('select'));retainer.add(new Option('Choose later',''));for(const p of others)retainer.add(new Option(labelOf(p),p.id));retainer.value=joint.retainedBy || '';
      const support=row('Temporary support',el('input'));support.maxLength=240;support.placeholder='Bench block, locating pin or clamp';support.value=joint.support || '';
      const held=[retainer,support].map(x=>x.parentElement),syncHeld=()=>held.forEach(r=>{r.hidden=hold.value!=='held';});hold.onchange=syncHeld;syncHeld();
      const tool=joint.tool || {},toolOn=row('Check driver access',el('input'));toolOn.type='checkbox';toolOn.checked=!!joint.tool;toolOn.style.width='auto';
      const plainNum=(label,v,opt)=>{const i=el('input');i.type='number';i.step='any';if(v!=null)i.value=v;if(!opt)i.required=true;return row(label,i);};
      const face=['X','Y','Z'].map((k,i)=>plainNum('Socket face '+k+' (mm)',tool.face?.[i] ?? 0));
      const toolAxis=row('Driver points along',el('select'));for(const a of axes)toolAxis.add(new Option(a.replace('-','−'),a));
      const ta=tool.axis,tk=ta?ta.findIndex(v=>Math.abs(v)===1):-1;toolAxis.value=tk>=0?(ta[tk]>0?'+':'-')+'XYZ'[tk]:'+Z';
      const bit=plainNum('Bit Ø (mm)',tool.diameter ?? 4),reach=plainNum('Reach (mm)',tool.length ?? 75),drive=plainNum('Drive Ø (mm)',tool.handleDiameter ?? 24),hex=plainNum('Side-entry hex bit (mm)',tool.hexMm,true);
      const toolRows=[...face,toolAxis,bit,reach,drive,hex].map(x=>x.parentElement),syncTool=()=>toolRows.forEach(r=>{r.hidden=!toolOn.checked;r.querySelectorAll('input').forEach(i=>{i.disabled=!toolOn.checked;});});toolOn.onchange=syncTool;syncTool();
      const ok=el('button','Save mounting','btn primary');ok.type='submit';form.append(ok);
      form.onsubmit=e=>{e.preventDefault();const to=parent.value,a=axis.value,vec=['X','Y','Z'].map(k=>a.endsWith(k)?(a[0]==='+'?1:-1):0);
        const prior=(c.mates || []).find(m=>m.part===to) || {},next={...prior,part:to,axis:vec,role:'mount',retention:hold.value};
        delete next.retainedBy;delete next.support;delete next.tool;
        if(next.retention==='held'){if(retainer.value)next.retainedBy=retainer.value;if(support.value.trim())next.support=support.value.trim();}
        if(toolOn.checked){const v=toolAxis.value;next.tool={face:face.map(i=>i.valueAsNumber),axis:['X','Y','Z'].map(k=>v.endsWith(k)?(v[0]==='+'?1:-1):0),diameter:bit.valueAsNumber,length:reach.valueAsNumber,handleDiameter:drive.valueAsNumber};if(hex.value!=='')next.tool.hexMm=hex.valueAsNumber;}
        const mates=(c.mates || []).filter(m=>m.part!==to && m.part!==c.placement?.parent).concat(next);
        save({component:id,definition:{placement:{parent:to,origin:origin.map((i,k)=>value(i,c.placement?.origin?.[k])),rotation:turn.map((i,k)=>value(i,c.placement?.rotation?.[k]))},mates},message:'Place '+id+' on '+to},'Saved its mounting.');};
      asm.append(el('h4','Where it mounts'),form);
    }
    body.append(asm);
    d.append(top,body,status);
    if(!d.isConnected){d.onclose=()=>{d.remove();if(sheetDialog===d)sheetDialog=null;};BoardDialogs.open(d,{x:close});}
    body.scrollTop=keep;
    (body.querySelector('details[open] input') || close).focus({preventScroll:true});
  }
  // ---- face loads (Analysis): a load case's force on one outer face of the selected component, saved as a new revision ----
  let faceLoadsRequest=0;
  // (round 2) where a load acts, for each anchor the CAD accepts: a planar face, a point in the component's mm, a point in its bounding box, a contact
  const mm=v=>'('+v.map(n=>+Number(n).toFixed(2)).join(', ')+') mm';
  function loadAnchor(f){
    if(f.face)return f.face+' face';
    if(f.point)return 'point '+mm(f.point);
    if(f.boundsPoint)return 'at '+f.boundsPoint.map(n=>Math.round(n*100)+' %').join(', ')+' of its box';
    if(f.contact)return 'contact with '+(byId[f.contact.part]?labelOf(byId[f.contact.part]):f.contact.part)+' at '+mm(f.contact.pointMm || []);
    return 'not placed';
  }
  async function faceLoadsSync(){
    if(!PROJECT)return;
    let box=$('face-loads');
    if(!box){box=projectElement('section',null,'face-loads');box.id='face-loads';box.setAttribute('aria-label','Face loads');$('ws-analysis').append(box);}
    if(WS!=='analysis')return;
    const n=++faceLoadsRequest,p=SELP && !SELP.reviewSource?SELP:null,el=projectElement;
    const head=el('h4','Loads'),list=el('div');box.replaceChildren(head,list);          // (round 2: an agent's loads sit at a point or a contact, not only on a face)
    if(!p){list.append(el('p','Select a part to see its loads.','small muted'));return;}
    head.append(el('small',' · '+labelOf(p)));
    let data;try{data=await railGet('component?'+new URLSearchParams({id:p.id,rev:PROJECT.revision}));}catch(e){if(n===faceLoadsRequest)list.append(el('p',e.message,'small muted'));return;}
    if(n!==faceLoadsRequest || WS!=='analysis')return;
    const c=data.component,loads=c.loads || [],editable=PROJECT.revision===PROJECT.head && c.policy==='parametric' && !!c.tip;
    // (12 Dec: what makes or runs something goes to the agent) adding or removing a load is a
    // request in the chat, with the component, the revision and its loads exactly as listed here; the list itself stays
    for(const [i,f] of loads.entries()){
      const text=f.case+' · '+loadAnchor(f)+' · ['+f.force.join(', ')+'] N'+(f.forceFrame==='world'?' (world axes) ':' ');
      const row=el('p',text,'face-load');
      if(editable)row.append(AnalysisView.chip('Remove',{kind:'load-remove',method:p.id+'.'+i,title:'Remove a load',label:labelOf(p),
        context:'component '+p.id+' · revision '+PROJECT.revision+' · load '+(i+1)+': '+text.trim(),text:'I would like to remove the load “'+f.case+' · '+loadAnchor(f)+'” from '+labelOf(p)+'.'}));
      list.append(row);
    }
    if(!loads.length)list.append(el('p','No load on this part yet.','small muted'));
    if(!editable){list.append(el('p',PROJECT.revision!==PROJECT.head?'An older design: open the latest to add loads.':'Loads can be added only to parts built from features.','small muted'));return;}
    list.append(AnalysisView.chip('Add a load',{kind:'load-add',method:p.id,title:'Add a load',label:labelOf(p),
      context:'component '+p.id+' · revision '+PROJECT.revision+' · '+(loads.length?loads.length+' loads: '+[...new Set(loads.map(f=>f.case))].join(', '):'no load yet'),
      text:'I would like to add a load on '+labelOf(p)+': '},{id:'face-load-add'}));
  }
  if(PROJECT)new MutationObserver(()=>{if(!$('ws-analysis').hidden)faceLoadsSync();}).observe($('ws-analysis'),{attributes:true,attributeFilter:['hidden']});
  // the timeline follows the selection: the Component track shows the revisions that changed it; Analysis shows its face loads
  function railSelectionChanged(){
    if(railOpen && trackKind()==='component')openSelectedTrack();
    if(PROJECT && WS==='analysis')faceLoadsSync();
  }
  // An old link to the retired CAD history page (the Inspector's History, a task, the chat) opens this timeline on that component and feature.
  let railAnchor='',railTrev=null;
  async function openHistoryAt(part,feature,rev){
    if(WS!=='design')setWs('design');
    if(part && byId[part] && SELP!==byId[part])select(byId[part]);
    railAnchor=feature || '';railTrev=rev ?? null;
    if(revisionTrack)revisionTrack.value=feature?'features':part?'component':'revisions';
    if(!railOpen)await openFeatureRail();else openSelectedTrack();
  }
  document.addEventListener('click',e=>{
    if(e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey)return;
    const a=e.target.closest?.('a[href]');if(!a)return;
    let u;try{u=new URL(a.href,location.href);}catch{return;}
    if(u.origin!==location.origin || u.pathname!==PROJECT_PATH+'history')return;
    e.preventDefault();const q=u.searchParams;
    openHistoryAt(q.get('part') || '',q.get('feature') || '',q.has('rev')?Number(q.get('rev')):null);
  });
  function projectPositions(){
    const controls=projectElement('div',null,'project-positions');
    if(PROJECT.poses.length<2)return controls;
    const axes=PROJECT.adjustments || [];
    if(axes.length){
      const reference=axes.map(a=>a.stations.indexOf(a.reference));
      const selected=PROJECT.pose.startsWith('position-')?PROJECT.pose.slice(9).split('-').map(Number):reference.slice();
      for(const [i,axis] of axes.entries()){
        const label=projectElement('label',axis.label),select=projectElement('select');
        select.setAttribute('aria-label',axis.label);
        for(const [index,value] of axis.stations.entries())select.add(new Option(value+(axis.kind==='pivot'?'°':' mm'),String(index)));
        select.value=String(selected[i]);
        select.onchange=()=>{
          const next=selected.slice();next[i]=Number(select.value);
          const pose=next.every((n,j)=>n===reference[j])?'riding':'position-'+next.join('-');
          openProjectPosition(PROJECT.revision,pose);
        };
        label.append(select);controls.append(label);
      }
      return controls;
    }
    for(const pose of PROJECT.poses){
      const button=projectElement('button',pose==='riding'?'Riding':'Folded','btn');button.type='button';
      button.setAttribute('aria-pressed',String(pose===PROJECT.pose));
      button.onclick=()=>openProjectPosition(PROJECT.revision,pose);controls.append(button);
    }
    return controls;
  }
  function removeProjectComponents(ids){
    const base=PROJECT.revision, dialog=projectElement('dialog',null,'project-sheet');
    dialog.setAttribute('aria-label','Remove components');
    const form=projectElement('form',null,'project-component-form');
    const title=projectElement('h3',ids.length===1?'Remove this component?':'Remove these '+ids.length+' components?');
    const names=projectElement('p',ids.map(id=>byId[id]?.name || id).join(', '));
    const status=projectElement('p');status.setAttribute('role','status');
    const cancel=projectElement('button','Cancel','btn'),save=projectElement('button','Remove','btn');cancel.type='button';save.type='submit';
    cancel.onclick=()=>dialog.close();form.append(title,names,status,cancel,save);
    form.onsubmit=async e=>{
      e.preventDefault();save.disabled=true;cancel.disabled=true;
      try{
        const token=document.querySelector('meta[name=project-token]').content;
        const response=await fetch(nativeBase+'/change',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':token},
          body:JSON.stringify({base,removeComponents:ids,message:ids.length===1?'Remove '+ids[0]:'Remove '+ids.length+' components'})});
        const result=await response.json();if(!response.ok)throw Error(result.error);
        ownRevisions.add(result.revision);dialog.close();await showProjectRevision(result.revision,'riding',true,'push');
      }catch(err){status.textContent=err.message;save.disabled=false;cancel.disabled=false;}
    };
    dialog.onclose=()=>dialog.remove();dialog.append(form);BoardDialogs.open(dialog);cancel.focus();
  }
  function projectComponentButton(){
    const button=projectElement('button','Add component','btn');button.type='button';
    button.onclick=addComponent;
    return button;
  }
  function addComponent(){          // (round 2: a project's Design panel and the board's timeline open this same dialog)
    {
      const dialog=projectElement('dialog',null,'project-sheet');dialog.setAttribute('aria-label','Add component');
      const form=projectElement('form',null,'project-component-form'),fields=projectElement('div');
      const input=(label,node)=>{const entry=projectElement('label',label);entry.append(node);return entry;};
      const name=projectElement('input');name.required=true;name.maxLength=100;
      const shape=projectElement('select');shape.add(new Option('Block','block'));shape.add(new Option('Cylinder','cylinder'));
      const dimensions={block:{width:40,depth:30,height:8},cylinder:{diameter:24,height:12}};
      const setDimensions=()=>fields.replaceChildren(...Object.entries(dimensions[shape.value]).map(([key,value])=>{
        const number=projectElement('input');number.type='number';number.name=key;number.step='any';number.min=.001;
        number.required=true;number.value=value;return input(key+' (mm)',number);
      }));
      shape.onchange=setDimensions;setDimensions();
      const save=projectElement('button','Create component','btn'),close=projectElement('button','Cancel','btn');
      save.type='submit';close.type='button';close.onclick=()=>dialog.close();
      const status=projectElement('p');status.setAttribute('role','status');
      form.append(input('Name',name),input('Starting feature',shape),fields,save,close,status);
      form.onsubmit=async e=>{
        e.preventDefault();save.disabled=true;close.disabled=true;
        try{
          const label=name.value.trim();if(!label)throw Error('Enter a component name.');
          const key=(label.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,68)||'part')+'-'+Math.random().toString(36).slice(2,10);
          const args=Object.fromEntries([...fields.querySelectorAll('input')].map(field=>[field.name,field.valueAsNumber]));
          const body={base:PROJECT?PROJECT.head:(await revisionRows()).head,component:key,message:'Create '+label,
                      definition:{name:label,features:[{id:'base',type:shape.value,args}],tip:1}};
          const token=await bomToken();
          const response=await fetch(nativeBase+'/change',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':token},body:JSON.stringify(body)});
          const result=await response.json();if(!response.ok)throw Error(result.error);
          if(!PROJECT){          // (round 2, the board: its 3D stays the published model; the new revision shows on the timeline, Open shows it whole)
            dialog.close();revState=null;boardRev=result.revision;
            if(revisionTrack)revisionTrack.value='revisions';if(railOpen)openSelectedTrack();else openFeatureRail();
            return;
          }
          ownRevisions.add(result.revision);dialog.close();
          await showProjectRevision(result.revision,'riding',true,'push');
          if(byId[key])select(byId[key]);
        }catch(e){status.textContent=e.message;save.disabled=false;close.disabled=false;}
      };
      dialog.onclose=()=>dialog.remove();dialog.append(form);BoardDialogs.open(dialog);name.focus();
    }
  }
  let projectGuideRequest=null, projectGuideModel=null, originalProjectScene=null, projectGuideEmpty=false;
  function showProjectAssemblyScene(){
    if(!projectGuideModel)return;
    const {parts:guideParts,quantum}=projectGuideModel;
    originalProjectScene={parts:parts.slice(),byId,quantum:QS};
    QS=quantum;parts.splice(0,parts.length,...guideParts);byId=Object.fromEntries(guideParts.map(p=>[p.id,p]));
  }
  function restoreProjectScene(){
    if(!originalProjectScene)return;
    const original=originalProjectScene;originalProjectScene=null;
    QS=original.quantum;parts.splice(0,parts.length,...original.parts);byId=original.byId;
  }
  async function projectAssemblyModel(plan){
    if(!plan.meshData)return null;
    // A saved folded or presentation pose can have different geometry from the verified joint positions.
    const bytes=await gunzip(b64ToBytes(plan.meshData)),previous=QS,guideParts=[];
    try{
      QS=plan.model.qs;
      for(const row of plan.model.parts){
        const g=gpuMesh(row.mesh,bytes);
        if(!g)throw Error('The browser could not load an assembly component.');
        guideParts.push(Object.assign({base:row.id,spec:.2},row,{g}));
      }
    }catch(error){
      for(const {g} of guideParts)for(const buffer of [g.vb,g.nb,g.ib,g.eb])if(buffer)gl.deleteBuffer(buffer);
      throw error;
    }finally{QS=previous;}
    return {parts:guideParts,quantum:plan.model.qs};
  }
  function loadProjectAssembly(retry=false){
    if(projectGuideRequest || projectGuideEmpty)return;
    if(!PROJECT.revision){
      const empty=$('as-project-status');empty.hidden=false;empty.textContent='Add CAD components to start an assembly guide.';return;
    }
    const pane=$('ws-assembly'),message=$('as-project-status');
    pane.classList.add('waiting');message.hidden=false;message.textContent='Loading assembly guide…';
    const generation=sceneGeneration;
    projectGuideRequest=(async()=>{
      const q=new URLSearchParams({rev:PROJECT.revision,pose:PROJECT.pose,format:'viewer'});
      let r,plan;
      do{
        const headers={Prefer:'respond-async'};
        if(retry===true)headers['X-Guide-Retry']='1';
        r=await fetch(PROJECT_PATH+'history/assembly?'+q,{headers});plan=await r.json();
        if(generation!==sceneGeneration)return;
        if(r.status===202){
          message.textContent=plan.state==='queued'?'Assembly check queued…':plan.component?'Checking '+plan.component+' · '+plan.paths+' paths tested':'Checking component paths and tool access…';
          await new Promise(resolve=>setTimeout(resolve,2000));
          if(generation!==sceneGeneration || WS!=='assembly')return;
          retry=false;
        }
      }while(r.status===202);
      if(!r.ok)throw Error(plan.error || 'Could not open this assembly guide.');
      if(!plan.story?.variants.project?.length){
        projectGuideEmpty=true;
        const count=plan.unattached ?? parts.length;
        message.textContent=count===1?'Single component · no assembly required.':count>1?count+' separate components · connect them to start a guide.':'Add CAD components to start an assembly guide.';
        return;
      }
      const model=await projectAssemblyModel(plan);
      if(generation!==sceneGeneration){disposeModel(model?.parts || []);return;}
      projectGuideModel=model;
      delete plan.meshData;delete plan.model;
      DATA.assembly=plan;pane.classList.remove('waiting');refreshPartFit();
      const outside=plan.unassignedParts || [];
      message.replaceChildren();message.hidden=!outside.length;
      if(outside.length){
        const details=projectElement('details'),list=projectElement('ul');
        for(const part of outside)list.append(projectElement('li',part.name));
        details.append(projectElement('summary',outside.length+(outside.length===1?' component':' components')+' outside this guide'),list);
        message.append(details);
      }

      if(WS==='assembly')setWs('assembly');
    })().catch(error=>{
      if(generation!==sceneGeneration)return;
      message.textContent=error.message+' ';
      const retry=projectElement('button','Retry','btn');retry.type='button';retry.onclick=()=>loadProjectAssembly(true);message.append(retry);
    }).finally(()=>{if(generation===sceneGeneration)projectGuideRequest=null;});
  }
  // Geometry, reactions and stress colours all use the same solved revision and world coordinates.
  let studyRequest=0,fieldRequest=0,activeStudy=null,studyField=null,previewLoads=[],momentReference=null;
  function clearStudy(){
    fieldRequest++;
    if(studyField)for(const buffer of [studyField.vb,studyField.nb,studyField.sb])gl.deleteBuffer(buffer);
    activeStudy=null;studyField=null;previewLoads=[];momentReference=null;
    GZ?.querySelectorAll('[data-native-force],[data-moment-reference]').forEach(node=>node.remove());
    legend();dirty();
  }
  function showStudyField(){
    return WS==='analysis' && $('ws-loads')?.dataset.section==='loads' && activeStudy?.revision===PROJECT?.revision && PROJECT?.pose==='riding' && !st.x && !st.steer && !st.spin;
  }
  function studyGeometry(field,study){
    if(field.project!==PROJECT.id || field.revision!==PROJECT.revision || field.part!==study.part || field.id!==study.id)throw Error('The stress field belongs to another study.');
    const {verticesMm,triangles,vonMisesMPa,maxMPa}=field;
    const vector=p=>Array.isArray(p) && p.length===3 && p.every(Number.isFinite);
    if(!Array.isArray(verticesMm) || !verticesMm.length || !verticesMm.every(vector) ||
       !Array.isArray(vonMisesMPa) || verticesMm.length!==vonMisesMPa.length || !Number.isFinite(maxMPa) || maxMPa<0 ||
       !vonMisesMPa.every(v=>Number.isFinite(v) && v>=0 && v<=maxMPa+Math.max(1e-8,1e-6*maxMPa)) ||
       !Array.isArray(triangles) || !triangles.length || !triangles.every(t=>Array.isArray(t) && t.length===3 && t.every(i=>Number.isInteger(i) && i>=0 && i<verticesMm.length)))throw Error('Incomplete stress field.');
    const n=triangles.length*3,positions=new Float32Array(n*3),normals=new Int8Array(n*3),stress=new Float32Array(n);
    let at=0;
    for(const face of triangles){
      const [a,b,c]=face.map(i=>verticesMm[i]),normal=nrm(cross(sub(b,a),sub(c,a))).map(v=>Math.round(127*v));
      for(const i of face){positions.set(verticesMm[i],at*3);normals.set(normal,at*3);stress[at++]=maxMPa?vonMisesMPa[i]/maxMPa:0;}
    }
    const upload=data=>{const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);return b;};
    return {world:true,n,maxMPa,vb:upload(positions),nb:upload(normals),sb:upload(stress)};
  }
  const studyNumber=n=>Number.isFinite(n)?Number(n.toPrecision(4)).toString():'—';
  function studyLoads(s){
    return [{at:s.loadPointMm,force:s.forceN,rings:s.loadRingsMm},{at:s.supportPointMm,force:s.reactionN,rings:s.supportRingsMm,reaction:true}];
  }
  function nativeLoadSvg(traceLoads){
    if(PROJECT.pose==='folded' || st.x || st.steer || st.spin || (WS==='analysis' && $('ws-loads').dataset.section!=='loads'))return '';
    const loads=traceLoads || (activeStudy?studyLoads(activeStudy):previewLoads);
    let out='';
    for(const load of loads){
      const component=byId[load.part || activeStudy?.part];
      if(!component || hidden(component))continue;
      const at=toScreen(load.at),force=load.force;
      if(!at || !force?.some(Boolean))continue;
      const colour=load.reaction?'var(--link)':'var(--orange)';
      const scale=pxmm(load.at)?.k;
      if(!scale)continue;
      const tip=toScreen(addv(load.at,nrm(force),-55/scale));
      if(!tip)continue;
      const length=Math.hypot(tip[0]-at[0],tip[1]-at[1]);
      let mark=arrow(tip,at,colour,null);
      if(length<12){
        const toward=dot(force,camAxes()[2])>0;
        mark='<g transform="translate('+at[0]+' '+at[1]+')" stroke="'+colour+'"><circle r="5" fill="var(--pane)"/>'+(toward?'<circle r="1.8" fill="'+colour+'"/>':'<path d="M-3 -3l6 6m0 -6l-6 6"/>')+'</g>';
      }
      out+='<g data-native-force="'+(load.reaction?'support':'load')+'"><title>'+ (load.reaction?'Support reaction':'Applied force')+' · '+studyNumber(Math.hypot(...force))+' N</title>'+
        (load.rings?.length?'<path fill="'+colour+'" fill-opacity=".22" stroke="'+colour+'" stroke-width="1" fill-rule="evenodd" d="'+AnalysisView.path(load.rings,toScreen)+'"/>':'')+mark+'</g>';
    }
    if(!traceLoads && momentReference && WS==='analysis'){
      const point=toScreen(momentReference);
      if(point && point.slice(0,2).every(Number.isFinite))out+='<g data-moment-reference="1" transform="translate('+point[0]+' '+point[1]+')"><title>Moment reference ['+momentReference.map(studyNumber).join(', ')+'] mm</title><circle r="5" fill="white" fill-opacity=".85" stroke="var(--ink)"/><path d="M-8 0h16m-8 -8v16" stroke="var(--ink)"/></g>';
    }
    return out;
  }
  async function loadStudyField(study,status){
    clearStudy();activeStudy=study;
    if(PROJECT.pose!=='riding'){status.textContent='Field available in the original pose.';dirty();return;}
    const stamp=fieldRequest;
    status.textContent='Loading stress field…';
    try{
      const url=new URL(study.fieldUrl,location.href);
      if(url.origin!==location.origin || !url.pathname.startsWith(PROJECT_PATH))throw Error('The stress field link is outside this project.');
      const response=await fetch(url);
      if(!response.ok)throw Error('Could not load the stress field.');
      const field=await response.json();
      if(stamp!==fieldRequest)return;
      studyField=studyGeometry(field,study);
      status.textContent='Von Mises stress · MPa';legend();dirty();
    }catch(error){
      if(stamp!==fieldRequest)return;
      const retry=projectElement('button','Retry','btn');retry.type='button';retry.onclick=()=>loadStudyField(study,status);
      status.replaceChildren(error.message+' ',retry);
    }
  }
  let supportRecord=null,supportLayer=null,supportMarkup='';
  function showSupportLayer(){
    if(!supportLayer)return;
    const valid=supportRecord && WS==='analysis' && supportRecord.revision===PROJECT?.revision && supportRecord.pose===PROJECT.pose &&
      $('ws-loads').dataset.section==='geometry' && !st.x && !st.steer && !st.spin;
    const svg=valid?AnalysisView.supportProjection(supportRecord,toScreen):'';
    if(supportMarkup!==svg){supportLayer.innerHTML=svg;supportMarkup=svg;}
    supportLayer.style.display=svg?'':'none';
  }
  document.addEventListener('cad-hide-geometry-check',()=>{
    supportRecord=null;showSupportLayer();
  });
  document.addEventListener('cad-show-geometry-check',async event=>{
    const row=event.detail;
    supportRecord=null;showSupportLayer();
    if(row?.kind!=='support-stability' || !PROJECT || row.revision!==PROJECT.revision || !PROJECT.poses.includes(row.pose))return;
    if(!supportLayer){
      supportLayer=document.createElementNS('http://www.w3.org/2000/svg','svg');
      supportLayer.classList.add('support-overlay');supportLayer.setAttribute('aria-label','Contact boundary, limiting tipping edge and pull point');
      $('view').append(supportLayer);window.BoardViewer.onFrame(showSupportLayer);
    }
    supportRecord=row;
    if(PROJECT.pose!==row.pose)await showProjectRevision(row.revision,row.pose,followHead,'push');
    if(supportRecord===row){showSupportLayer();dirty();}
  });

  function analysisAction(label, text, context){          // (12 Dec: an action that would make or run something is a request to the agent, in the chat)
    const button=AnalysisView.chip(label,{kind:'analysis',method:label.toLowerCase().replace(/[^a-z]+/g,'-'),title:label,label:PROJECT.name,
      context:['revision '+PROJECT.revision,context].filter(Boolean).join(' · '),text});
    button.classList.add('analysis-action');
    return button;
  }
  function loadComponents(loads, balance, missing){
    const el=projectElement('div',null,'analysis-balance');
    const vector=v=>'['+v.map(studyNumber).join(', ')+']';
    if(missing.length)el.append(projectElement('p','Forces not placed yet · '+missing.join(', '),'analysis-unresolved'));
    if(!balance || !loads.length)return el;
    // One table: the magnitude, then the components (numerical noise below 1e-9 of the largest component reads as 0).
    const clean=v=>{const big=Math.max(...v.map(Math.abs));return v.map(x=>Math.abs(x)<=big*1e-9?0:x);};
    const table=projectElement('table',null,'force-table balance-table'),head=table.createTHead().insertRow(),body=table.createTBody();
    table.setAttribute('aria-label','Load case balance');
    const n3=x=>Number.isFinite(x)?Number(x.toPrecision(3)).toString():'—';
    for(const label of ['','Total','X','Y','Z']){const th=projectElement('th',label);th.scope='col';head.append(th);}
    const ref=balance.aboutMm || [0,0,0],momentLabel=ref.some(Boolean)?'Turning force about '+vector(ref)+' mm':'Turning force';          // (13 Dec: plain words, not F and M)
    for(const [name,raw,unit] of [['Force',balance.resultantN,'N'],[momentLabel,balance.momentNm,'N·m']]){
      const v=clean(raw),row=body.insertRow(),th=projectElement('th',name+' · '+unit);th.scope='row';row.append(th);
      row.append(projectElement('td',n3(Math.hypot(...v)),'num strong'),...v.map(x=>projectElement('td',n3(x),'num')));
    }
    if(!balance.complete)table.createCaption().textContent='Placed forces only';
    el.append(table);
    const detail=projectElement('details',null,'analysis-applied'),list=projectElement('table',null,'analysis-inputs');
    detail.append(projectElement('summary','Applied forces · '+loads.length));
    const header=list.createTHead().insertRow();
    for(const label of ['Part','Force and where it pushes']){
      const th=projectElement('th',label);th.scope='col';header.append(th);
    }
    const rows=list.createTBody();
    for(const load of loads){
      const row=rows.insertRow(),th=projectElement('th',byId[load.part]?labelOf(byId[load.part]):load.part);th.scope='row';
      const cell=projectElement('td');cell.append(projectElement('strong',vector(load.force)+' N'),projectElement('small',vector(load.at)+' mm'));
      if(load.contactPart)cell.append(projectElement('small',(byId[load.contactPart]?labelOf(byId[load.contactPart]):load.contactPart)+
        ' · '+Number(load.area.toPrecision(5))+' mm² contact'));
      row.append(th,cell);
    }
    detail.append(list);el.append(detail);return el;
  }
  function renderProjectAnalysis(data){
    const host=$('ws-loads'),cases=data.pending?data.caseNames:Object.keys(data.cases || {});
    const studies=(data.studies || []).filter(s=>s.revision===PROJECT.revision && Object.hasOwn(byId,s.part));
    const linkParams=new URLSearchParams(location.hash.slice(1)),linked=linkParams.get('study'),linkedCheck=linkParams.get('check');
    const linkedCalc=linkParams.get('calc'),linkedLoad=linkParams.get('load'),linkedCase=linkParams.get('case');
    const loadChecks=(data.loadChecks || []).filter(r=>r.revision===PROJECT.revision && (r.pose||'riding')===PROJECT.pose);
    const previous=linkedLoad?'load-'+linkedLoad:linkedCase?'case-'+linkedCase:linked?'study-'+linked:$('project-analysis-case')?.value;
    const projection=$('project-analysis-plane')?.value;
    const unavailable=!!(linkedLoad && !loadChecks.some(r=>r.id===linkedLoad) || linkedCase && !cases.includes(linkedCase) || linked && !studies.some(s=>s.id===linked));
    const subject=linkedLoad?'saved load check':linkedCase?'load case':'stress test';
    const missingMessage='This '+subject+' is unavailable for this design in this position.';
    const openKeys=new Set(Array.from(host.querySelectorAll('details[data-analysis-calculation][open]'),el=>el.dataset.analysisCalculation));
    const openChecks=new Set(Array.from(host.querySelectorAll('details[data-analysis-check][open]'),el=>el.dataset.analysisCheck));
    host.replaceChildren();clearStudy();
    host.classList.add('project-analysis');
    if(data.questions?.length){
      const q=projectElement('section',null,'analysis-questions');q.append(projectElement('h3','Measurements needed'));
      for(const row of data.questions){
        const button=projectElement('button',row.title,'btn');button.type='button';button.dataset.measureProject=PROJECT_ID;button.dataset.measureId=row.id;q.append(button);
      }
      host.append(q);
    }
    const nav=projectElement('div',null,'analysis-tabs');nav.setAttribute('role','tablist');nav.setAttribute('aria-label','Engineering analysis');
    const loadPanel=projectElement('section'),mathPanel=projectElement('section'),geoPanel=projectElement('section');
    const saved=data.calculations || [], exact=saved.filter(row=>row.revision===PROJECT.revision);
    const choices=[['loads',studies.length?'Loads & stress':'Loads',cases.length+studies.length,loadPanel],
                   ['calculations','Calculations',new Set(saved.map(row=>row.title)).size,mathPanel]];
    const checks=data.geometryChecks || [],currentChecks=checks.filter(check=>check.revision===PROJECT.revision);
    if(checks.length || linkedCheck)choices.push(['geometry','Geometry',currentChecks.length || checks.length,geoPanel]);
    const showSection=(key,focus=false)=>{
      if(key!=='geometry' && host.dataset.section==='geometry')document.dispatchEvent(new Event('cad-hide-geometry-check'));
      host.dataset.section=key;host.dataset.sectionRevision=String(PROJECT.revision);
      legend();dirty();
      for(const [id,,,pane] of choices){
        const button=nav.querySelector('[data-section="'+id+'"]'),chosen=id===key;
        button.setAttribute('aria-selected',String(chosen));button.tabIndex=chosen?0:-1;pane.hidden=!chosen;
        if(chosen && focus)button.focus({preventScroll:true});
      }
    };
    for(const [id,name,count,pane] of choices){
      const button=projectElement('button',name);
      button.type='button';button.setAttribute('role','tab');button.dataset.section=id;button.id='analysis-tab-'+id;
      pane.id='analysis-pane-'+id;pane.setAttribute('role','tabpanel');pane.setAttribute('aria-labelledby',button.id);
      button.setAttribute('aria-controls',pane.id);button.append(projectElement('small',String(count)));nav.append(button);
      const activate=(chosen,focus=false)=>{
        const q=new URLSearchParams(location.hash.slice(1));
        if(chosen!=='loads')for(const name of ['study','case','load'])q.delete(name);
        if(chosen!=='calculations')q.delete('calc');
        if(chosen!=='geometry')q.delete('check');
        history.replaceState(history.state,'','#'+q);showSection(chosen,focus);
      };
      button.onclick=()=>activate(id);
      button.onkeydown=e=>{
        if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;
        e.preventDefault();const ids=choices.map(c=>c[0]),i=ids.indexOf(id);
        const n=e.key==='Home'?0:e.key==='End'?ids.length-1:(i+(e.key==='ArrowRight'?1:-1)+ids.length)%ids.length;
        activate(ids[n],true);
      };
    }
    host.append(nav,loadPanel,mathPanel);if(checks.length || linkedCheck)host.append(geoPanel);
    const remembered=host.dataset.sectionRevision===String(PROJECT.revision)?host.dataset.section:null;
    const initial=!cases.length && !studies.length?(currentChecks.length?'geometry':saved.length?'calculations':'loads'):'loads';
    showSection(linkedCalc?'calculations':linkedCheck?'geometry':linked || linkedCase || linkedLoad?'loads':choices.some(c=>c[0]===remembered)?remembered:initial);
    if(data.pending && !linkedLoad){
      const notice=projectElement('p','Placing the forces on the model…','small muted');notice.setAttribute('role','status');loadPanel.append(notice);
    }else if(cases.length || studies.length || loadChecks.length || unavailable){
      const select=projectElement('select'),plane=projectElement('select'),figure=projectElement('figure',null,'force-sketch');
      const body=projectElement('section'),status=projectElement('p',null,'map-source');
      select.id='project-analysis-case';plane.id='project-analysis-plane';
      select.setAttribute('aria-label','Study or load case');plane.setAttribute('aria-label','Projection');status.setAttribute('role','status');
      for(const s of studies)select.add(new Option(s.name+' · '+labelOf(byId[s.part]),'study-'+s.id));
      for(const name of cases)select.add(new Option(name,'case-'+name));
      if(loadChecks.length){
        const group=projectElement('optgroup');group.label='Saved load checks';
        for(const row of loadChecks){
          const ref=row.aboutMm?.some(Boolean)?' · about ['+row.aboutMm.map(studyNumber).join(', ')+'] mm':' · CAD origin';
          group.append(new Option(row.case+ref,'load-'+row.id));
        }
        select.append(group);
      }
      const names=Object.keys(data.profiles || {}).filter(k=>data.profiles[k]);
      for(const name of names)plane.add(new Option(name,name));plane.hidden=!names.length;
      if(names.includes(projection))plane.value=projection;
      const solved=!linkedCase && previous?.startsWith('case-') && studies.find(s=>s.name===previous.slice(5));
      if(unavailable){
        const prompt=new Option('Choose a stress test or a load case','');prompt.disabled=true;select.add(prompt,0);select.value='';
      }
      else if(solved)select.value='study-'+solved.id;
      else if([...select.options].some(o=>o.value===previous))select.value=previous;
      const chosenTrace=()=>select.value.startsWith('load-')?loadChecks.find(r=>r.id===select.value.slice(5)):null;
      function visibleLoads(){
        const trace=chosenTrace();
        if(trace)return trace.applied.map(row=>{
          const match=(data.cases?.[trace.case] || []).find(r=>r.part===row.part && r.at.every((v,i)=>Math.abs(v-row.atMm[i])<1e-8) && r.force.every((v,i)=>Math.abs(v-row.forceN[i])<1e-8));
          return {...match,...row,at:row.atMm,force:row.forceN};
        });
        const study=studies.find(s=>'study-'+s.id===select.value);
        return study?studyLoads(study):(data.cases?.[select.value.slice(5)] || []);
      }
      const plot=()=>{
        const loads=visibleLoads();
        figure.innerHTML=AnalysisView.graphic(data.profiles?.[plane.value],loads,esc(plane.value)+' projection');
        figure.hidden=!figure.innerHTML;
      };
      const change=()=>{
        clearStudy();body.replaceChildren();status.replaceChildren();
        if(!select.value){status.textContent=missingMessage;figure.hidden=true;dirty();return;}
        const s=studies.find(s=>'study-'+s.id===select.value);
        if(s){
          body.append(projectElement('p',[labelOf(byId[s.part]),s.scope].join(' · '),'small muted'));
          const table=projectElement('table',null,'force-table'),tbody=document.createElement('tbody');
          const add=(name,value)=>{const row=tbody.insertRow(),th=projectElement('th',name);th.scope='row';row.append(th,projectElement('td',value));};
          // (13 Dec: text anyone can understand) plain names; whether the result
          // settled on a finer mesh is its one line (the changes it settled by are in the study's record)
          add('Highest stress',studyNumber(s.peakMPa)+' MPa');add('Largest movement',studyNumber(s.displacementMm)+' mm');
          if(s.meanLoadedAlongForceMm!=null)add('Average movement where it is pushed',studyNumber(s.meanLoadedAlongForceMm)+' mm');
          if(s.section)add('Average stress through the middle',studyNumber(s.section.meanNormalMPa)+' MPa · '+studyNumber(s.section.areaMm2)+' mm²');
          add('Force',studyNumber(Math.hypot(...s.forceN))+' N · '+s.loadedFace);
          add('Force at the supports',studyNumber(Math.hypot(...s.reactionN))+' N · '+s.fixedFace);
          add('Result settled',s.converged?'Yes':'No');
          table.append(tbody);body.append(table);
          if(s.supportBasis)body.append(projectElement('p',s.supportBasis,'small muted'));
          if(s.materialSource){
            const source=projectElement('p',null,'small muted');
            let url;try{url=new URL(s.materialSource);}catch{}
            if(url?.protocol==='https:'){const a=projectElement('a','Material data');a.href=url.href;a.target='_blank';a.rel='noopener';source.append(a);}
            else source.textContent=s.materialSource;
            body.append(source);
          }
          loadStudyField(s,status);
        }else{
          const trace=chosenTrace(),name=trace?trace.case:select.value.slice(5);previewLoads=visibleLoads();
          const missing=trace?trace.unresolved:(data.missing?.[name] || []);
          momentReference=trace?.aboutMm?.some(Boolean)?trace.aboutMm:null;
          body.append(loadComponents(previewLoads,trace || data.mechanics?.[name],missing));
          if(missing.length)body.append(analysisAction('Place the missing forces','I would like you to place the forces of “'+name+'” that are not placed yet: ','case '+name+' · unresolved: '+missing.join(', ')));
          status.textContent='';
        }
        plot();legend();dirty();
      };
      select.onchange=()=>{
        const q=new URLSearchParams(location.hash.slice(1));
        for(const name of ['study','case','load','calc','check'])q.delete(name);
        for(const name of ['study','case','load'])if(select.value.startsWith(name+'-'))q.set(name,select.value.slice(name.length+1));
        history.replaceState(history.state,'','#'+q);change();
      };
      plane.onchange=plot;
      const controls=projectElement('div',null,'analysis-selectors');controls.append(select,plane);
      loadPanel.append(controls,figure,body,status);change();
    }else{
      loadPanel.append(projectElement('p',unavailable?missingMessage:(PROJECT.revision?'No load case for this design yet.':'Load cases can be added once a part is drawn.'),'small muted'));
    }
    // (13 Dec) no chip that only starts a request (a new calculation, the loads a design needs): the user asks the chat; the chips that carry what
    // the user points at stay (a part's load, the forces not placed yet)
    AnalysisView.renderCalculations(mathPanel,saved,PROJECT.revision,PROJECT_PATH,openKeys,linkedCalc,PROJECT.pose);
    AnalysisView.renderGeometry(geoPanel,checks,PROJECT.revision,PROJECT_PATH,linkedCheck,openChecks,id=>byId[id]?labelOf(byId[id]):id,PROJECT.adjustments);
  }
  async function openProjectAnalysis(refresh=false){
    const host=$('ws-loads');
    if(!refresh && host.dataset.loaded)return;
    const stamp=++studyRequest;
    if(!host.dataset.loaded)host.textContent='Reading analysis…';
    host.dataset.loaded='1';
    const generation=sceneGeneration;
    try{
      const route='analysis?rev='+PROJECT.revision+'&pose='+encodeURIComponent(PROJECT.pose);
      const data=await railGet(route+'&summary=1');
      if(stamp!==studyRequest || generation!==sceneGeneration)return;
      renderProjectAnalysis(data);
      if(data.pending){
        const full=await railGet(route);
        if(stamp===studyRequest && generation===sceneGeneration)renderProjectAnalysis(full);
      }
    }catch(error){
      if(stamp!==studyRequest || generation!==sceneGeneration)return;
      clearStudy();delete host.dataset.loaded;
      const retry=projectElement('button','Retry','btn');retry.type='button';retry.onclick=()=>openProjectAnalysis(true);
      const loadPanel=host.querySelector('#analysis-pane-loads');
      (loadPanel || host).replaceChildren(error.message+' ',retry);
    }
  }
  document.addEventListener('native-measurements-updated',event=>{
    if(PROJECT && event.detail?.project===PROJECT_ID){
      if(WS==='analysis')openProjectAnalysis(true);else delete $('ws-loads').dataset.loaded;
    }
  });
  document.addEventListener('native-study-saved',event=>{
    if(PROJECT && event.detail?.revision===PROJECT.revision){
      if(WS==='analysis')openProjectAnalysis(true);else delete $('ws-loads').dataset.loaded;
    }
  });
  document.addEventListener('visibilitychange',()=>{
    if(PROJECT && !document.hidden && WS==='analysis')openProjectAnalysis(true);
  });
  // (13 Dec) the project's name in the header: a click on it renames the project (the brief agent's name never replaces the owner's own); a name the
  // agent wrote while the page is open shows at once (project-brief.js: 'project-named')
  function showProjectName(){
    const title=document.querySelector('header h1'),name=projectElement('button',PROJECT.name,'ptitle-name');          // (10 Dec, layout: the title alone; the brief's one line beside it opens the brief)
    name.type='button';name.setAttribute('aria-label','Rename '+PROJECT.name);name.onclick=renameProject;
    title.replaceChildren(name);title.title=PROJECT.name;document.title=PROJECT.name;
    $('cv').setAttribute('aria-label','3D CAD model of '+PROJECT.name);
  }
  function renameProject(){
    const title=document.querySelector('header h1'),field=projectElement('input',null,'ptitle-edit');
    field.value=PROJECT.name;field.maxLength=100;field.setAttribute('aria-label','Project name');field.size=Math.max(8,PROJECT.name.length+2);
    let done=false;
    async function finish(save,keys){          // (keys: ended with Enter or Esc, the focus back on the name; a click elsewhere keeps its own)
      if(done)return;done=true;
      const next=field.value.trim().replace(/\s+/g,' ');
      if(save && next && next!==PROJECT.name){
        try{
          const r=await fetch(PROJECT_PATH+'rename',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':await bomToken()},body:JSON.stringify({name:next})});
          const j=await r.json().catch(()=>({}));if(!r.ok)throw Error(j.error||'The name was not saved.');
          PROJECT.name=j.name;
        }catch(error){showProjectName();title.title=error.message;return;}
      }
      showProjectName();if(keys)title.querySelector('button').focus();
    }
    field.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();finish(true,true);}else if(e.key==='Escape'){e.preventDefault();e.stopPropagation();finish(false,true);}};
    field.onblur=()=>finish(true,false);
    title.replaceChildren(field);field.focus();field.select();
  }
  document.addEventListener('project-named',e=>{
    if(!PROJECT || !e.detail?.name || e.detail.name===PROJECT.name || document.querySelector('header h1 input'))return;
    PROJECT.name=e.detail.name;showProjectName();
  });
  function renderProjectControls(){
    showProjectName();
    const design=$('design-actions');design.replaceChildren();design.hidden=false;
    if(PROJECT.revision===PROJECT.head)design.append(projectComponentButton());          // (14 Dec: no Drawings button: a part's drawing is in its Inspector)
    // (14 Dec, the review: the Drawings pane was still built and registered, so a hash change or BoardViewer.setWs('drafter') opened it: it is gone;
    // setWs opens Design for that name)
  }
  function setupProjectWorkspace(){
    // (14 Dec) no Drawings workspace: a part's drawing, STEP and DXF are in its Inspector (partLinks), as the board's
    renderProjectControls();enableHistory();
    $('ws-assembly').classList.add('project-guide','waiting');
    if(!/^https?:$/.test(location.protocol))return;
    setInterval(pollProjectHead,3000);
    document.addEventListener('visibilitychange',pollProjectHead);
    window.addEventListener('popstate',()=>{
      const q=new URLSearchParams(location.search),pinned=q.has('rev');
      const revision=pinned?Number(q.get('rev')):PROJECT.head, pose=q.get('pose') || 'riding';
      if(revision!==PROJECT.revision || pose!==PROJECT.pose)showProjectRevision(revision,pose,!pinned,'pop');
      else followHead=!pinned;
    });
  }

  // ---------------- load ----------------
  function gunzip(bytes) {
    if (typeof DecompressionStream === 'undefined') return Promise.reject(new Error('THIS BROWSER CANNOT UNPACK THE MODEL: USE A CURRENT CHROME, SAFARI OR FIREFOX'));
    return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  }
  function disposeModel(items){
    for(const g of new Set(items.flatMap(p=>p.routeGpu?[p.sourceGpu,...Object.values(p.routeGpu)]:[p.g || p])))for(const buffer of [g.vb,g.nb,g.ib,g.eb])if(buffer)gl.deleteBuffer(buffer);
  }
  function unpackParts(model,buf){
    const next=[],protos={},allocated=[];
    try{
      for(const [key,record] of Object.entries(model.protos)){
        protos[key]=gpuMesh(record,buf,model.qs);if(protos[key])allocated.push(protos[key]);
      }
      for(const r of model.parts){
        const p={...r},g=r.proto?protos[r.proto]:gpuMesh(r.mesh,buf,model.qs);
        if(!g)continue;
        if(!r.proto)allocated.push(g);
        p.g=g;
        if(r.harness_meshes){
          p.sourceGpu=g;p.routeGpu={};
          for(const [kit,record] of Object.entries(r.harness_meshes)){
            const checked=gpuMesh(record,buf,model.qs);
            if(checked){p.routeGpu[kit]=checked;allocated.push(checked);}
          }
          p.g=p.routeGpu[KIT] || g;
        }
        if(r.proto){
          const m=r.m;p.inst=new Float32Array([m[0],m[4],m[8],0,m[1],m[5],m[9],0,m[2],m[6],m[10],0,m[3],m[7],m[11],1]);p.small=true;
        }
        p.spec=/steel|stainless/.test(p.mat || '')?.5:/al/.test(p.mat || '')?.32:.1;
        p.base=p.id.split('@')[0];next.push(p);
      }
    }catch(error){disposeModel(allocated);throw error;}
    return next;
  }
  function indexParts(){
    byId=Object.fromEntries(parts.map(p=>[p.id,p]));BYB={};
    for(const p of parts)(BYB[p.base] ||= []).push(p);
  }
  function init(buf, sbuf) {
    BLOB=buf;parts.push(...unpackParts(DATA.parts,buf));indexParts();
    if (sbuf) R.maps.forEach(function (r) { var g = gpuStress(r, sbuf); if (g) SM[r.run][r.part] = g; });
    $('loading').hidden = true;
    makeTree(); buildTree(); sideTab('activity');
    // Fit the first CAD frame to the saved panel width while the live activity request is pending.
    if(document.querySelector('meta[name=board-token],meta[name=project-token]'))sideLive(true);
    else sideOpen(false,false);
    kinInit(); HOOKS.push(gzDraw); HOOKS.push(drawTriad);
    applyTheme(); updatePose(); setView('persp'); wsInit();
    if (!PROJECT && HASH.kit) setKit(HASH.kit);
    if (!PROJECT && HASH.rear) setRear(HASH.rear);
    if (HASH.mode || HASH.col) setCol(HASH.mode || HASH.col);
    if (!PROJECT && HASH.fold) setFold(HASH.fold);
    if (HASH.view) setView(HASH.view);
    if (HASH.style) setStyle(HASH.style);
    if (HASH.disp) setDisp(HASH.disp);
    if (HASH.iso && byId[HASH.iso]) isolate([HASH.iso]);
    if (WS === 'assembly' && AS) assemblyLink(HASH.chapter,HASH.step,HASH.sub);
    if (HASH.part && byId[HASH.part] && !offVariant(byId[HASH.part])) { select(byId[HASH.part]); if (HASH.stress) setFocus(true); }
    new ResizeObserver(function(){
      if(WS==='analysis')frameLoads();
      else dirty();
    }).observe($('view'));
    window.addEventListener('resize', dirty);
    window.BoardViewer = {
      ready: true, activityNeeds, applyAppearance, openProjectPosition, parts: parts, state: st, cam: cam, setKit: setKit, setRear: setRear, setCol: setCol, setFold: setFold, setView: setView, fitView: fitView,
      setSteer: function (deg) { setX(0); st.steer = MV.steer = +deg || 0; updatePose(); mechSync(); },
      select: function (id) { chooseParts(byId[id] ? [byId[id]] : [], 'replace'); }, showStress: setFocus,
      hide: function (ids) { ids.forEach(function (i) { HID[i] = 1; }); hiddenHud(); paintTree(); dirty(); }, showAll: showAll,
      choose: function (ids, mode) { chooseParts((ids || []).map(function (i) { return byId[i]; }).filter(Boolean), mode || 'replace'); },          // (10 Dec: the one write path, for checks and the work dashboard)
      frame: function (ids) { var L = ids && ids.length ? listOf(ids) : []; fitSelection(L); },          // (fly to these parts, or everything)
      setTree: function (open) { setTree(open !== false, false); }, redraw: dirty, poseB: function () { return B; },
      isolate: isolate, setStyle: setStyle, raycast: raycast, pickMany: pickMany, toScreen: toScreen, bodyToScreen: function (body, p) { return B[body] ? toScreen(xfP(B[body], p)) : null; },
      reviewImage, reviewDescription, snapshot: snapshot, viewpoint: viewpoint, setViewpoint: setViewpoint, pulse: function (ids, cols) { PULSE = {}; (ids || []).forEach(function (i) { PULSE[String(i).split('@')[0]] = (cols && cols[i]) || 1; }); dirty(); },          // (6 Dec: each part in its job's colour)
      tipInfo: function (fn) { TIPX = fn; }, setXray: function (on) { setXray(on !== false); }, xray: function () { return focused()?.id || null; }, xraySet: function () { return Object.keys(XSET || {}); }, see: function () { return Object.keys(TR); },
      toggleSee: toggleSee, goView: goView, home: function () { $('vhome').click(); }, setOrtho: setOrtho, views: function () { return Object.keys(CUBE); }, flying: function () { return !!TW; },
      mark: function (ids) { MARK = {}; (ids || []).forEach(function (i) { MARK[i] = 1; }); dirty(); }, changed: function (m) { CHG = m || {}; if (SELP) paint(); },
      onFrame: function (fn) { HOOKS.push(fn); }, canvas: cv, selected: function () { return SELP ? SELP.id : null; }, isolated: function () { return Object.keys(ISO); },
      selection: function () { return selectedParts.map(function (p) { return p.id; }); }, bom: function () { return ensureBomModel(); },          // (14 Dec: the Buy page reads the BOM rows: workshop.js)
      copies: function () { return reviewCopies.map(function (p) { return p.id; }); }, depthPreview: function () { return depthPreview ? depthPreview.id : null; }, hidden: function () { return Object.keys(HID); },
      pause: function (on) { on = !!on; if (on !== PAUSED) { PAUSED = on; if (!on) dirty(); } },
      label: function (id) { return byId[id] ? labelOf(byId[id]) : id; }, has: function (id) { return !!byId[id]; }, theme: function () { return theme; },
      side: { tab: sideTab, open: sideOpen, live: sideLive, mode: function (m, g) { if (SIDE.setMode) SIDE.setMode(m, g); }, modeNow: function () { return SIDE.mode; }, current: function () { return SIDE.tab; }, fold: function (on, kept) { if (SIDE.fold) SIDE.fold(on, kept); } },
      known: function (id) { return !!(byId[id] || BYB[id]); }, box: function (ids) { return boxOf(ids); }, centre: function () { if (BCV !== POSEV) { BC = bounds(null); BCV = POSEV; } return BC; },
      hover: function (ids) { HOVT = ids && ids.length ? expand(ids) : null; dirty(); }, xrayParts: xrayParts, xset: function () { return !!XSET; }, lit: function () { return WS === 'manufacturing' ? [...printParts] : null; },          // (11 Dec: the parts Manufacturing draws solid; the rest are ghosts)
      posev: function () { return POSEV; },
      assemblyScene: assemblyScene, assemblyGo: function (c, s) { if (AS) assemblyStep(c, false, s); }, assemblyState: function () { return AS && AS.op ? { key: AS.key, index: AS.index, sub: AS.sub, focus: AS.elecFocus ? [...AS.elecFocus] : null, colors: AS.wireColor ? Object.keys(AS.wireColor).length : 0 } : null; },          // (11 Dec: the guide's Electronics, wiring.js)
      taskLook: taskLook, taskLookEnd: taskLookEnd,          // (10 Dec: a task's card X-rays its parts through the one selection, then puts back what was there)
      setX: setX, mech: function () { return MV; }, anchor: anchorOf, setTool: setTool, tool: function () { return TOOL; }, setDisp: setDisp, disp: function () { return st.disp; },
      setSection: setSection, sec: SEC, measures: function () { return MEAS.map(measLen); }, adj: adjOf, gizmo: function () { return SELP ? gzBasis(SELP) : null; }, measureAt: measureClick,
      ws: function () { return WS; }, setWs: setWs, wsDots: wsDots, setTheme: setTheme, rear: function () { return REAR; }, unit: function () { return UNIT; },
      setUnit: function (u) { if (!UNEXT[u]) return; UNIT = u; try { localStorage.setItem(UNIT_KEY, u); } catch (e) { /* this visit only */ } dirty(); },          // (Settings: the forces' labels on the model)
      group: function (id) { var p = byId[id] || (BYB[id] || [])[0]; if (!p) return ''; return GROUPS[sectionIndex(p, FAST.test(p.id) ? fastenerHosts() : null)][0]; }
    };
    Object.assign(window.BoardViewer, { cover: setCover, freeArea: freeArea, partMesh: partMesh });          // (12 Dec, wiring.js: the docked wiring panel; wiring-real.js: the realistic drawing)
    document.dispatchEvent(new Event('board-viewer-ready'));          // (10 Dec, round 2: the work dashboard starts in this same task, so there is no moment where the viewer is ready and its controls are not)
  }
  var jobs = [gunzip(b64ToBytes($('meshdata').textContent.trim()))], sEl2 = $('stressdata');
  jobs.push(sEl2 && sEl2.textContent.trim() ? gunzip(b64ToBytes(sEl2.textContent.trim())) : Promise.resolve(null));
  Promise.all(jobs).then(function (r) { init(r[0], r[1]); enableHistory(); if(HASH.feature)railAnchor=HASH.feature; if(/^\d+$/.test(HASH.trev || ''))railTrev=+HASH.trev; if(WS==='design' && /^https?:$/.test(location.protocol) && (HASH.timeline==='1' || HASH.feature || /^\d+$/.test(HASH.trev || '')))openFeatureRail(false); })          /* (11 Dec: closed on load; only a link to a feature or a revision opens it) */.catch(function (e) { $('loading').textContent = String(e.message || e); });
})();
