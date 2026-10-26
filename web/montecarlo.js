// Monte Carlo on top of simulate() in model_core.js. Every choice here is argued in docs/monte_carlo_design.md:
// two-pool stationary block bootstrap (equity monthly, house/rent/CPI/repo quarterly), drift anchored on the
// user's inputs with a median calibration, Geltner alpha drawn per path, single-flat shock, bounded repo.
// Runs in a Web Worker (montecarlo.worker.js) and in Node for tests. Needs simulate() in scope.

const MC_DEFAULTS = {
  n: 2000, seed: 20261026, sigmaFlat: 0.05,
  mode: 'anchored',        // 'history': medians at historical rates; 'replay': history in order, no resampling
  replayStart: null,       // 'YYYY-MM', a BIS mid-quarter month (Feb/May/Aug/Nov), for mode 'replay'
  window: 67,              // pool S quarters: 67 (from 2009) or 60 (real rent and CPI only, from 2011)
  rho: 0,                  // equity-house correlation sensitivity (design §8a)
  house: 'bootstrap',      // 'ar-aic' | 'ar4': AR-sieve sensitivity (design §3a), never a user mode
  blockE: null, blockS: null,   // null = market.json defaults (6 months, 12 quarters)
  alphaFixed: false,       // true: Geltner alpha = estimate on every path (design analysis only)
  zeroShocks: false,       // every driver exactly at its target, no randomness: must equal the calculator
  calib: 10000,            // the first `calib` paths set the median calibration in every run, so Standard is a prefix of Precise
  delta: null,             // reuse a calibration from a run with the same seed, horizon and shape options (see calibrate)
  chunk: 500, lite: false, reset: 'tenure', maxTenureYears: 30, quarters: null,
};
const MC_COUNTS = { standard: 2000, precise: 10000 };
const FULL_EVERY = 2000;   // full live summary (fans, drivers) every this many paths; headline figures every chunk

// ---- random numbers: integer-only generator, arithmetic-only normals (bit-identical on every JS engine) ----
const TWO32 = 4294967296;
const rotl = (x, k) => (x << k) | (x >>> (32 - k));
function splitmix32(a) {
  return () => {
    a = (a + 0x9e3779b9) | 0;
    let t = a ^ (a >>> 16); t = Math.imul(t, 0x21f0aaad); t ^= t >>> 15; t = Math.imul(t, 0x735a2d97);
    return (t ^ (t >>> 15)) >>> 0;
  };
}
function xoshiro128ss(s0, s1, s2, s3) {
  let a = s0 | 0, b = s1 | 0, c = s2 | 0, d = s3 | 0;
  return () => {
    const r = Math.imul(rotl(Math.imul(b, 5), 7), 9) >>> 0, t = b << 9;
    c ^= a; d ^= b; b ^= c; a ^= d; c ^= t; d = rotl(d, 11);
    return r;
  };
}
function pathRng(seed, i) {   // path i's stream depends only on (seed, i): chunking and device speed can't change it
  const sm = splitmix32((seed + Math.imul(i, 0x9e3779b9)) | 0);
  return xoshiro128ss(sm(), sm(), sm(), sm());
}
function randIndex(next, T) {  // uniform on 0..T-1 without modulo bias
  const lim = TWO32 - (TWO32 % T);
  let u; do u = next(); while (u >= lim);
  return u % T;
}
function lnA(x) {   // natural log from + - * / only (Math.log is implementation-approximated)
  let e = 0;
  while (x > 1.4142135623730951) { x /= 2; e++; }
  while (x < 0.7071067811865476) { x *= 2; e--; }
  const s = (x - 1) / (x + 1), s2 = s * s;
  let term = s, sum = 0;
  for (let k = 1; k < 60; k += 2) { sum += term / k; term *= s2; }
  return 2 * sum + e * 0.6931471805599453;
}
function sqrtA(y) {
  if (y <= 0) return 0;
  let k = 1;
  while (y > 4) { y /= 4; k *= 2; }
  while (y < 1) { y *= 4; k /= 2; }
  let r = (y + 1) / 2;
  for (let i = 0; i < 8; i++) r = (r + y / r) / 2;
  return r * k;
}
// Acklam's inverse normal CDF (relative error < 1.2e-9)
const ACK_A = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00];
const ACK_B = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01];
const ACK_C = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00];
const ACK_D = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00];
function normInv(p) {
  const tail = q => (((((ACK_C[0] * q + ACK_C[1]) * q + ACK_C[2]) * q + ACK_C[3]) * q + ACK_C[4]) * q + ACK_C[5]) /
    ((((ACK_D[0] * q + ACK_D[1]) * q + ACK_D[2]) * q + ACK_D[3]) * q + 1);
  if (p < 0.02425) return tail(sqrtA(-2 * lnA(p)));
  if (p > 0.97575) return -tail(sqrtA(-2 * lnA(1 - p)));
  const q = p - 0.5, r = q * q;
  return (((((ACK_A[0] * r + ACK_A[1]) * r + ACK_A[2]) * r + ACK_A[3]) * r + ACK_A[4]) * r + ACK_A[5]) * q /
    (((((ACK_B[0] * r + ACK_B[1]) * r + ACK_B[2]) * r + ACK_B[3]) * r + ACK_B[4]) * r + 1);
}
const normal = next => normInv((next() + 0.5) / TWO32);

// ---- context: pools anchored on the targets ----
const meanOf = a => a.reduce((s, x) => s + x, 0) / a.length;
const sdOf = a => { const m = meanOf(a); return Math.sqrt(a.reduce((s, x) => s + (x - m) * (x - m), 0) / (a.length - 1)); };

function mcContext(params, market, o) {
  const mc = market.mc, Hy = params.horizon;
  if (!Number.isInteger(Hy) || Hy < 1) throw new Error('Monte Carlo needs a whole number of years');
  const N = 12 * Hy, Q = o.quarters || 4 * Hy;
  const off = o.window === 60 ? mc.pool_s.window60_offset : 0;
  const h = mc.house_obs.x;
  const desmooth = a => { const r = []; for (let t = 1; t < h.length; t++) r.push((h[t] - a * h[t - 1]) / (1 - a)); return r.slice(off); };
  const rent = mc.pool_s.rent.slice(off), cpi = mc.pool_s.cpi.slice(off), drepo = mc.pool_s.drepo.slice(off);
  const E = mc.pool_e.x, TS = rent.length;
  const hist = o.mode !== 'anchored';
  // annual log targets (design §2)
  const tgt = hist
    ? { eq: 12 * meanOf(E), house: 4 * meanOf(h), rent: 4 * meanOf(rent), cpi: 4 * meanOf(cpi) }
    : { eq: Math.log(1 + params.equityRet - params.ter), house: Math.log(1 + params.appreciation),
        rent: Math.log(1 + params.rentEsc), cpi: Math.log(1 + params.costEsc) };
  const anchor = (a, per, t) => { const m = meanOf(a); return a.map(x => o.zeroShocks ? t / per : x - m + t / per); };
  const nA = Math.round(mc.alpha.max / mc.alpha.step);
  const H = [];
  for (let k = 0; k <= nA; k++) H.push(anchor(desmooth(k * mc.alpha.step), 4, tgt.house));
  const dr = [].concat(...drepo), drMean = meanOf(dr);
  const ctx = {
    o, params, market, Hy, N, Q, tgt, hist,
    E: o.mode === 'replay' ? E.slice() : anchor(E, 12, tgt.eq), TE: E.length,
    H, Hraw: [desmooth(0)], TS,
    R: o.mode === 'replay' ? rent : anchor(rent, 4, tgt.rent),
    C: o.mode === 'replay' ? cpi : anchor(cpi, 4, tgt.cpi),
    DR: drepo.map(row => row.map(x => o.mode === 'replay' ? x : (o.zeroShocks ? 0 : x - drMean))),
    thrE: Math.floor(TWO32 / (o.blockE || mc.blocks.equity_months)),
    thrS: Math.floor(TWO32 / (o.blockS || mc.blocks.slow_quarters)),
    alphaHat: mc.alpha.hat, alphaSe: mc.alpha.se, alphaStep: mc.alpha.step, nA,
    bounds: mc.repo.bounds,
  };
  ctx.sdE = sdOf(ctx.E); ctx.sdH = sdOf(H[Math.round(mc.alpha.hat / mc.alpha.step)]);
  if (o.house !== 'bootstrap') {
    const fit = mc.ar_sieve[o.house === 'ar4' ? 'ar4' : 'aic'];
    const roots = companionStable(fit.phi);
    if (!roots) throw new Error('AR-sieve fit is not stationary');
    ctx.ar = fit;
  }
  // repo start and loan spread
  if (o.mode === 'replay') {
    const s = monthNum(o.replayStart);
    if (![1, 4, 7, 10].includes(s % 12)) throw new Error('replay must start at a BIS mid-quarter month (Feb/May/Aug/Nov)');
    ctx.eStart = s + 1 - monthNum(mc.pool_e.start);
    ctx.sStart = (s + 3 - monthNum(mc.pool_s.first_block)) / 3;
    if (ctx.eStart < 0 || ctx.sStart < 0 || ctx.eStart + N > ctx.TE || ctx.sStart + Q > TS) throw new Error('replay window outside the pools');
    ctx.q0 = marketValue(market, 'repo', s);
    ctx.L0 = marketValue(market, 'loan_rate', s + 1);
    ctx.spread = market.meta.loan_rate.spread;
  } else {
    ctx.q0 = market.mc.repo.latest; ctx.L0 = params.loanRate; ctx.spread = params.loanRate - ctx.q0;
  }
  return ctx;
}

function companionStable(phi) {   // crude stationarity check: simulate the deterministic recursion from a unit shock
  let x = phi.map(() => 0); x[0] = 1;
  for (let t = 0; t < 400; t++) { const v = phi.reduce((s, f, j) => s + f * x[j], 0); x = [v].concat(x.slice(0, -1)); }
  return Math.abs(x[0]) < 1e-6;
}

// ---- one path's random drivers (log changes), before median calibration ----
// Draw order per path: alpha, equity blocks, slow blocks, AR residuals (sensitivity only), monthly flat shocks,
// quarterly common shocks (correlation sensitivity only). sumsOnly stops before the flat shocks, which the
// calibration doesn't need (it would otherwise draw 240 normals per path for 10,000 paths).
function drawPath(ctx, i, sumsOnly) {
  const { o, N, Q, TE, TS } = ctx, replay = o.mode === 'replay';
  const next = pathRng(o.seed, i);
  let alpha = ctx.alphaHat;
  const zA = replay ? 0 : normal(next);
  if (!o.alphaFixed && !replay) alpha = Math.min(ctx.nA * ctx.alphaStep, Math.max(0, ctx.alphaHat + ctx.alphaSe * zA));
  const ai = replay ? 0 : Math.round(alpha / ctx.alphaStep);
  const eq = new Float64Array(N), ke = new Int32Array(N);
  let j = 0;
  for (let m = 0; m < N; m++) {
    if (replay) j = ctx.eStart + m;
    else if (m === 0 || next() < ctx.thrE) j = randIndex(next, TE);
    else j = (j + 1) % TE;
    ke[m] = j; eq[m] = ctx.E[j];
  }
  const ks = new Int32Array(Q);
  for (let q = 0; q < Q; q++) {
    if (replay) j = ctx.sStart + q;
    else if (q === 0 || next() < ctx.thrS) j = randIndex(next, TS);
    else j = (j + 1) % TS;
    ks[q] = j;
  }
  const h = new Float64Array(Q), r = new Float64Array(Q), c = new Float64Array(Q);
  const houseCol = replay ? ctx.Hraw[0] : ctx.H[ai];
  for (let q = 0; q < Q; q++) { h[q] = houseCol[ks[q]]; r[q] = ctx.R[ks[q]]; c[q] = ctx.C[ks[q]]; }
  if (ctx.ar && !o.zeroShocks) {   // AR-sieve house (sensitivity): replaces the bootstrapped house column
    const { phi, resid } = ctx.ar, p = phi.length, buf = new Float64Array(p), burn = 40;
    for (let t = 0; t < burn + Q; t++) {
      let v = resid[randIndex(next, resid.length)];
      for (let k = 0; k < p; k++) v += phi[k] * buf[k];
      for (let k = p - 1; k > 0; k--) buf[k] = buf[k - 1];
      buf[0] = v;
      if (t >= burn) h[t - burn] = v + ctx.tgt.house / 4;
    }
  }
  const zf = new Float64Array(N), zq = new Float64Array(Q), mix = o.rho && !o.zeroShocks;
  if (!replay && (!sumsOnly || mix)) {
    for (let m = 0; m < N; m++) zf[m] = normal(next);
    if (mix) for (let q = 0; q < Q; q++) zq[q] = normal(next);
  }
  if (mix) {   // design §8a: variance-preserving common quarterly shock
    const w = Math.sqrt(Math.abs(o.rho)), s = Math.sign(o.rho), k = Math.sqrt(1 - w * w);
    const mE = ctx.tgt.eq / 12, mH = ctx.tgt.house / 4;
    for (let m = 0; m < N; m++) eq[m] = mE + k * (eq[m] - mE) + w * ctx.sdE * zq[Math.floor(m / 3)] / Math.sqrt(3);
    for (let q = 0; q < Q; q++) h[q] = mH + k * (h[q] - mH) + s * w * ctx.sdH * zq[q];
  }
  const sum = a => { let t = 0; for (let k = 0; k < a.length; k++) t += a[k]; return t; };
  return { alpha, eq, ke, ks, h, r, c, zf, sums: { eq: sum(eq), house: sum(h), rent: sum(r), cpi: sum(c) } };
}

const medianOf = a => { const s = Float64Array.from(a).sort(), k = s.length; return k % 2 ? s[(k - 1) / 2] : (s[k / 2 - 1] + s[k / 2]) / 2; };

// design §2 step 2: constant per-period shifts so the median horizon log growth equals the target exactly.
// Anchoring is a pure offset, so the shifts depend on the seed, horizon and shape options but not on the growth
// inputs: the drift grid and strip can reuse the main run's shifts (opts.delta).
function calibrate(ctx) {
  const { o, N, Hy } = ctx, Q = 4 * Hy;
  if (o.mode === 'replay') return { eq: 0, house: 0, rent: 0, cpi: 0 };
  const S = { eq: [], house: [], rent: [], cpi: [] };
  for (let i = 0; i < o.calib; i++) { const d = drawPath(ctx, i, true); for (const key in S) S[key].push(d.sums[key]); }
  return {
    eq: (ctx.tgt.eq * Hy - medianOf(S.eq)) / N, house: (ctx.tgt.house * Hy - medianOf(S.house)) / Q,
    rent: (ctx.tgt.rent * Hy - medianOf(S.rent)) / Q, cpi: (ctx.tgt.cpi * Hy - medianOf(S.cpi)) / Q,
  };
}

// ---- one path through the engine ----
function runPath(ctx, delta, i) {
  const { o, N, Hy, params } = ctx, d = drawPath(ctx, i);
  const fund = new Array(N), house = new Array(N), rent = new Array(N), cpi = new Array(N), loanRate = new Array(N);
  const sf = (o.zeroShocks || o.mode === 'replay') ? 0 : o.sigmaFlat / Math.sqrt(12);
  let flatSum = 0, qq = ctx.q0, qPrev = ctx.q0, L = ctx.L0, loanSum = 0;
  const [lo, hi] = ctx.bounds;
  for (let m = 0; m < N; m++) {
    const q = Math.floor(m / 3);
    fund[m] = Math.exp(d.eq[m] + delta.eq) - 1;
    const fs = sf * d.zf[m]; flatSum += fs;
    house[m] = Math.exp((d.h[q] + delta.house) / 3 + fs) - 1;
    rent[m] = Math.exp((d.r[q] + delta.rent) / 3) - 1;
    cpi[m] = Math.exp((d.c[q] + delta.cpi) / 3) - 1;
    if (m % 3 === 1) L = qPrev + ctx.spread;        // EBLR: reset on the repo at the end of the previous quarter
    loanRate[m] = L; loanSum += L;
    qq += ctx.DR[d.ks[q]][m % 3];
    if (o.mode !== 'replay') while (qq < lo || qq > hi) qq = qq < lo ? 2 * lo - qq : 2 * hi - qq;
    qq = Math.round(qq * 1e6) / 1e6;                // keep repo on an exact grid so equal levels compare equal
    qPrev = qq;
  }
  const res = simulate(Object.assign({}, params, { horizon: Hy }),
    { fast: true, paths: { house, fund, rent, cpi, loanRate }, reset: o.reset, maxTenureYears: o.maxTenureYears });
  const defl = [1];
  let cc = 1;
  for (let m = 0; m < N; m++) { cc *= 1 + cpi[m]; if ((m + 1) % 12 === 0) defl.push(cc); }
  let worst = Infinity, worstYear = 0, roll = 0;
  for (let m = 0; m < N; m++) { roll += d.eq[m]; if (m >= 12) roll -= d.eq[m - 12]; if (m >= 11 && roll < worst) { worst = roll; worstYear = Math.floor((m - 11) / 12) + 1; } }
  const post = params.taxMode !== 'pre';
  const yA = res.yearly.map(y => post ? y.aNet : y.aPre), yB = res.yearly.map(y => post ? y.bNet : y.bPre);
  const yr = (a, k, per) => { let t = 0; for (let x = k * per; x < (k + 1) * per; x++) t += a[x]; return t; };
  const arith = { eq: 0, house: 0, rent: 0, cpi: 0 };
  for (let k = 0; k < Hy; k++) {
    arith.eq += Math.exp(yr(d.eq, k, 12) + 12 * delta.eq) - 1;
    arith.house += Math.exp(yr(d.h, k, 4) + 4 * delta.house) - 1;
    arith.rent += Math.exp(yr(d.r, k, 4) + 4 * delta.rent) - 1;
    arith.cpi += Math.exp(yr(d.c, k, 4) + 4 * delta.cpi) - 1;
  }
  return {
    A: res.aNet, B: res.bNet, yA, yB, defl, loanEndMonth: res.loanEndMonth, alpha: d.alpha,
    houseLog: d.sums.house + 4 * Hy * delta.house,
    cagr: {
      eq: Math.exp((d.sums.eq + N * delta.eq) / Hy) - 1,
      house: Math.exp((d.sums.house + 4 * Hy * delta.house) / Hy) - 1,
      flat: Math.exp((d.sums.house + 4 * Hy * delta.house + flatSum) / Hy) - 1,
      rent: Math.exp((d.sums.rent + 4 * Hy * delta.rent) / Hy) - 1,
      cpi: Math.exp((d.sums.cpi + 4 * Hy * delta.cpi) / Hy) - 1,
    },
    flatLog: flatSum, avgLoan: loanSum / N, worstEqYear: worstYear, arith,
  };
}

// ---- summaries ----
function pct(sorted, p) {   // linear interpolation between order statistics
  const x = (sorted.length - 1) * p, lo = Math.floor(x), hi = Math.ceil(x);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (x - lo);
}
function ranks(a) {
  const idx = Array.from(a.keys()).sort((i, j) => a[i] - a[j]), r = new Float64Array(a.length);
  for (let k = 0; k < idx.length;) {
    let e = k; while (e + 1 < idx.length && a[idx[e + 1]] === a[idx[k]]) e++;
    for (let t = k; t <= e; t++) r[idx[t]] = (k + e) / 2;
    k = e + 1;
  }
  return r;
}
function spearman(x, y) {
  const rx = ranks(x), ry = ranks(y), mx = meanOf(rx), my = meanOf(ry);
  let sxy = 0, sxx = 0, syy = 0;
  for (let i = 0; i < rx.length; i++) { const a = rx[i] - mx, b = ry[i] - my; sxy += a * b; sxx += a * a; syy += b * b; }
  return sxx && syy ? sxy / Math.sqrt(sxx * syy) : 0;
}
function dist(a) {
  const s = Float64Array.from(a).sort(), k = s.length, q5 = pct(s, 0.05), q95 = pct(s, 0.95);
  let lo = 0, nlo = 0, hi = 0, nhi = 0;
  for (const x of s) { if (x <= q5) { lo += x; nlo++; } if (x >= q95) { hi += x; nhi++; } }
  return { p5: q5, p10: pct(s, 0.1), p25: pct(s, 0.25), p50: pct(s, 0.5), p75: pct(s, 0.75), p90: pct(s, 0.9), p95: q95,
    mean: meanOf(s), esLow: lo / nlo, esHigh: hi / nhi, n: k };
}

function summarize(ctx, rows, quick) {   // quick: headline only (live updates between full refreshes)
  const n = rows.length, Hy = ctx.Hy;
  const gap = rows.map(r => r.B - r.A), gapReal = rows.map(r => (r.B - r.A) / r.defl[Hy]);
  const wins = gap.filter(g => g > 0).length, P = wins / n;
  const out = { n, seed: ctx.o.seed, P, se: Math.sqrt(P * (1 - P) / n), gap: dist(gap), gapReal: dist(gapReal) };
  if (ctx.o.lite || quick) return out;
  out.gaps = Float64Array.from(gap); out.gapsReal = Float64Array.from(gapReal);
  out.A = dist(rows.map(r => r.A)); out.B = dist(rows.map(r => r.B));
  out.Areal = dist(rows.map(r => r.A / r.defl[Hy])); out.Breal = dist(rows.map(r => r.B / r.defl[Hy]));
  const band = (pick) => { const keys = ['p10', 'p25', 'p50', 'p75', 'p90'], o = {}; keys.forEach(k => o[k] = []);
    for (let y = 0; y <= Hy; y++) { const s = Float64Array.from(rows.map(r => pick(r, y))).sort(); keys.forEach(k => o[k].push(pct(s, +k.slice(1) / 100))); }
    return o; };
  out.fan = { A: band((r, y) => r.yA[y]), B: band((r, y) => r.yB[y]),
    Areal: band((r, y) => r.yA[y] / r.defl[y]), Breal: band((r, y) => r.yB[y] / r.defl[y]) };
  const drivers = [['Index-fund return', r => r.cagr.eq], ['Your flat’s price growth', r => r.cagr.flat], ['Rent growth', r => r.cagr.rent],
    ['Average loan rate', r => r.avgLoan], ['Year of the worst equity 12 months', r => r.worstEqYear]];
  const win = rows.filter((r, i) => gap[i] > 0), lose = rows.filter((r, i) => gap[i] <= 0);
  out.drivers = drivers.map(([name, f]) => ({ name, rho: spearman(rows.map(f), gap),
    medWin: win.length ? medianOf(win.map(f)) : null, medLose: lose.length ? medianOf(lose.map(f)) : null }));
  out.growth = {};
  for (const k of ['eq', 'house', 'rent', 'cpi'])
    out.growth[k] = { target: Math.exp(ctx.tgt[k]) - 1, median: medianOf(rows.map(r => r.cagr[k])), arith: meanOf(rows.map(r => r.arith[k] / Hy)) };
  return out;
}

// Run n paths; onChunk(summary) after every chunk (live refinement): headline figures each chunk, the full
// summary (fans, drivers, growth) every `calib` paths, so the cost stays linear in n. Returns the final summary.
function runMC(params, market, options, onChunk) {
  const o = Object.assign({}, MC_DEFAULTS, options);
  const ctx = mcContext(params, market, o), delta = o.delta || calibrate(ctx), rows = [];
  for (let i = 0; i < o.n; i++) {
    rows.push(runPath(ctx, delta, i));
    if (onChunk && ((i + 1) % o.chunk === 0) && i + 1 < o.n) onChunk(summarize(ctx, rows, (i + 1) % FULL_EVERY !== 0));
  }
  const s = summarize(ctx, rows);
  s.delta = delta;
  return s;
}
