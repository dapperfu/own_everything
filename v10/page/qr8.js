  function qrSVG(text) {
    var M = qrMatrix(text); if (!M) return '';
    var n = M.length, q = 4, d = '';
    for (var y = 0; y < n; y++) for (var x = 0; x < n; x++) if (M[y][x]) d += 'M' + (x + q) + ' ' + (y + q) + 'h1v1h-1z';
    return '<svg viewBox="0 0 ' + (n + 2 * q) + ' ' + (n + 2 * q) + '" shape-rendering="crispEdges" role="img" aria-label="QR code of the pairing link"><rect width="' + (n + 2 * q) + '" height="' + (n + 2 * q) + '" fill="#fff"/><path fill="#000" d="' + d + '"/></svg>';
  }
  function gfMul(x, y) { var z = 0; for (var i = 7; i >= 0; i--) { z = (z << 1) ^ ((z >>> 7) * 0x11D); z ^= ((y >>> i) & 1) * x; } return z; }
  function rsDiv(deg) {                                               // the Reed-Solomon generator polynomial of this degree (highest term first, without its leading 1)
    var r = [], i, j, root = 1; for (i = 0; i < deg - 1; i++) r.push(0); r.push(1);
    for (i = 0; i < deg; i++) { for (j = 0; j < r.length; j++) { r[j] = gfMul(r[j], root); if (j + 1 < r.length) r[j] ^= r[j + 1]; } root = gfMul(root, 2); }
    return r;
  }
  function rsRem(data, div) { var r = div.map(function () { return 0; }); data.forEach(function (b) { var f = b ^ r.shift(); r.push(0); div.forEach(function (c, i) { r[i] ^= gfMul(c, f); }); }); return r; }
  function qrRaw(v) { var r = (16 * v + 128) * v + 64; if (v >= 2) { var na = Math.floor(v / 7) + 2; r -= (25 * na - 10) * na - 55; if (v >= 7) r -= 36; } return r; }          // data modules of a version
  function qrAlign(v, n) { if (v === 1) return []; var na = Math.floor(v / 7) + 2, st = Math.ceil((v * 4 + 4) / (na * 2 - 2)) * 2, r = [6]; for (var p = n - 7; r.length < na; p -= st) r.splice(1, 0, p); return r; }
  function qrMask(k, x, y) {
    switch (k) {
      case 0: return (x + y) % 2 === 0; case 1: return y % 2 === 0; case 2: return x % 3 === 0; case 3: return (x + y) % 3 === 0;
      case 4: return (Math.floor(x / 3) + Math.floor(y / 2)) % 2 === 0; case 5: return x * y % 2 + x * y % 3 === 0;
      case 6: return (x * y % 2 + x * y % 3) % 2 === 0; default: return ((x + y) % 2 + x * y % 3) % 2 === 0;
    }
  }
  function qrMatrix(text) {
    var ECC = [0, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26], BLK = [0, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5];          // M: error correction codewords per block, blocks (versions 1 to 10)
    var s = unescape(encodeURIComponent(text)), data = [], i, j, v, cap = 0;
    for (i = 0; i < s.length; i++) data.push(s.charCodeAt(i));
    for (v = 1; v <= 10; v++) { cap = Math.floor(qrRaw(v) / 8) - ECC[v] * BLK[v]; if (4 + (v < 10 ? 8 : 16) + 8 * data.length <= cap * 8) break; }
    if (v > 10) return null;
    var bits = [], put = function (x, k) { for (var q = k - 1; q >= 0; q--) bits.push((x >>> q) & 1); };
    put(4, 4); put(data.length, v < 10 ? 8 : 16); data.forEach(function (b) { put(b, 8); });          // byte mode, the count, the bytes
    put(0, Math.min(4, cap * 8 - bits.length)); put(0, (8 - bits.length % 8) % 8);
    for (var pad = 0xEC; bits.length < cap * 8; pad ^= 0xEC ^ 0x11) put(pad, 8);
    var cw = []; for (i = 0; i < bits.length; i += 8) { var c = 0; for (j = 0; j < 8; j++) c = (c << 1) | bits[i + j]; cw.push(c); }
    var nb = BLK[v], ec = ECC[v], rawCw = Math.floor(qrRaw(v) / 8), nShort = nb - rawCw % nb, sLen = Math.floor(rawCw / nb), dv = rsDiv(ec), blocks = [], k = 0, all = [];
    for (i = 0; i < nb; i++) { var dat = cw.slice(k, k + sLen - ec + (i < nShort ? 0 : 1)); k += dat.length; var e = rsRem(dat, dv); if (i < nShort) dat.push(0); blocks.push(dat.concat(e)); }
    for (i = 0; i < blocks[0].length; i++) for (j = 0; j < nb; j++) if (i !== sLen - ec || j >= nShort) all.push(blocks[j][i]);          // interleaved
    var n = v * 4 + 17, M = [], F = [];
    for (i = 0; i < n; i++) { M.push([]); F.push([]); for (j = 0; j < n; j++) { M[i].push(false); F[i].push(false); } }
    var set = function (x, y, d) { M[y][x] = d; F[y][x] = true; };
    for (i = 0; i < n; i++) { set(6, i, i % 2 === 0); set(i, 6, i % 2 === 0); }          // timing
    [[3, 3], [n - 4, 3], [3, n - 4]].forEach(function (p) {          // finders and their separators
      for (var dy = -4; dy <= 4; dy++) for (var dx = -4; dx <= 4; dx++) { var x = p[0] + dx, y = p[1] + dy, r = Math.max(Math.abs(dx), Math.abs(dy)); if (x >= 0 && x < n && y >= 0 && y < n) set(x, y, r !== 2 && r !== 4); }
    });
    var al = qrAlign(v, n);
    for (i = 0; i < al.length; i++) for (j = 0; j < al.length; j++) {
      if ((i === 0 && j === 0) || (i === 0 && j === al.length - 1) || (i === al.length - 1 && j === 0)) continue;
      for (var ay = -2; ay <= 2; ay++) for (var ax = -2; ax <= 2; ax++) set(al[i] + ax, al[j] + ay, Math.max(Math.abs(ax), Math.abs(ay)) !== 1);
    }
    var format = function (mask) {                                    // error correction M (00) and the mask, BCH-coded, twice
      var d = mask, r = d, q; for (q = 0; q < 10; q++) r = (r << 1) ^ ((r >>> 9) * 0x537);
      var fb = ((d << 10) | r) ^ 0x5412, g = function (q2) { return ((fb >>> q2) & 1) === 1; };
      for (q = 0; q <= 5; q++) set(8, q, g(q));
      set(8, 7, g(6)); set(8, 8, g(7)); set(7, 8, g(8));
      for (q = 9; q < 15; q++) set(14 - q, 8, g(q));
      for (q = 0; q < 8; q++) set(n - 1 - q, 8, g(q));
      for (q = 8; q < 15; q++) set(8, n - 15 + q, g(q));
      set(8, n - 8, true);
    };
    format(0);
    if (v >= 7) {                                                     // the version, BCH-coded, twice
      var vr = v; for (i = 0; i < 12; i++) vr = (vr << 1) ^ ((vr >>> 11) * 0x1F25);
      var vb = (v << 12) | vr; for (i = 0; i < 18; i++) { var bt = ((vb >>> i) & 1) === 1, a = n - 11 + i % 3, b2 = Math.floor(i / 3); set(a, b2, bt); set(b2, a, bt); }
    }
    var bi = 0;                                                       // the codewords, in the zigzag from the bottom right
    for (var right = n - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      for (var vert = 0; vert < n; vert++) for (j = 0; j < 2; j++) {
        var x = right - j, y = ((right + 1) & 2) === 0 ? n - 1 - vert : vert;
        if (!F[y][x] && bi < all.length * 8) { M[y][x] = ((all[bi >>> 3] >>> (7 - (bi & 7))) & 1) === 1; bi++; }
      }
    }
    var apply = function (mk) { for (var y = 0; y < n; y++) for (var x = 0; x < n; x++) if (!F[y][x] && qrMask(mk, x, y)) M[y][x] = !M[y][x]; };
    var line = function (get) {                                       // one row or column: runs of 5 or more, and finder-like 1:1:3:1:1 with 4 light modules on a side
      var p = 0, run = 1, a = [], q; for (q = 0; q < n; q++) a.push(get(q) ? 1 : 0);
      for (q = 1; q < n; q++) { if (a[q] === a[q - 1]) { run++; if (run === 5) p += 3; else if (run > 5) p++; } else run = 1; }
      var s1 = a.join(''); for (q = s1.indexOf('10111010000'); q >= 0; q = s1.indexOf('10111010000', q + 1)) p += 40;
      for (q = s1.indexOf('00001011101'); q >= 0; q = s1.indexOf('00001011101', q + 1)) p += 40;
      return p;
    };
    var penalty = function () {
      var p = 0, dark = 0, x, y;
      for (y = 0; y < n; y++) p += line(function (q) { return M[y][q]; });
      for (x = 0; x < n; x++) p += line(function (q) { return M[q][x]; });
      for (y = 0; y < n - 1; y++) for (x = 0; x < n - 1; x++) { var c = M[y][x]; if (c === M[y][x + 1] && c === M[y + 1][x] && c === M[y + 1][x + 1]) p += 3; }
      for (y = 0; y < n; y++) for (x = 0; x < n; x++) if (M[y][x]) dark++;
      return p + 10 * Math.floor(Math.abs(dark * 100 / (n * n) - 50) / 5);
    };
    var base = M.map(function (r) { return r.slice(); }), best = 0, bestP = Infinity;
    for (var mk = 0; mk < 8; mk++) { apply(mk); format(mk); var pp = penalty(); if (pp < bestP) { bestP = pp; best = mk; } for (i = 0; i < n; i++) M[i] = base[i].slice(); }
    apply(best); format(best);
    return M;
  }
