// Every simulation figure in docs/monte_carlo_design.md, from the committed simulator (web/montecarlo.js).
// Prints JSON; pipeline/mc/design_report.py renders it into the doc. Deterministic for a given market.json (V8).
const { runMC, mcContext, drawPath, calibrate, runPath, market, BASE } = require('../../tests/engine.js');

const STD = 2000, PRECISE = 10000, VR_PATHS = 4000;
const DEF = { n: STD, seed: 20261026, sigmaFlat: 0.05, mode: 'anchored', replayStart: null, window: 67, rho: 0, house: 'bootstrap',
  blockE: null, blockS: null, alphaFixed: false, zeroShocks: false, calib: 10000, chunk: 500, lite: false, reset: 'tenure', maxTenureYears: 30, quarters: null };
const P = opts => { const s = runMC(BASE, market, Object.assign({ lite: true }, opts)); return { P: s.P, se: s.se }; };
const mean = a => a.reduce((s, x) => s + x, 0) / a.length;
const sd = a => { const m = mean(a); return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1)); };
const corr = (x, y) => { const mx = mean(x), my = mean(y); let a = 0, b = 0, c = 0; x.forEach((v, i) => { a += (v - mx) * (y[i] - my); b += (v - mx) ** 2; c += (y[i] - my) ** 2; }); return a / Math.sqrt(b * c); };
const vr = (x, k) => { const m = mean(x), d = x.map(v => v - m), s = []; for (let t = 0; t + k <= d.length; t++) { let u = 0; for (let j = 0; j < k; j++) u += d[t + j]; s.push(u); }
  const v1 = d.reduce((a, v) => a + v * v, 0) / d.length, ms = mean(s); return (s.reduce((a, v) => a + (v - ms) ** 2, 0) / s.length) / (k * v1); };

const out = {};

// base case: Precise is the headline, Standard shown beside it
const base = runMC(BASE, market, { n: PRECISE });
const std = runMC(BASE, market, { n: STD });
const calc = require('../../tests/engine.js').simulate(Object.assign({}, BASE), { fast: true });
out.base = { P: base.P, se: base.se, P_std: std.P, se_std: std.se, gap: base.gap, gapReal: base.gapReal, calc_gap: calc.gap,
  growth: base.growth, delta: base.delta, horizon: BASE.horizon };

// drift: median before calibration, from the calibration shift
out.drift = {};
for (const [k, per] of [['eq', 12], ['house', 4], ['rent', 4], ['cpi', 4]]) {
  const g = base.growth[k];
  out.drift[k] = { target: g.target, uncal_median: Math.exp(Math.log(1 + g.target) - base.delta[k] * per) - 1, median: g.median, arith: g.arith };
}

// pool S window
out.window = { P67: P({}), P60: P({ window: 60 }) };

// correlation sensitivity, with the realised quarterly equity-house correlation
out.rho = {};
for (const rho of [-0.3, 0, 0.3]) {
  const ctx = mcContext(BASE, market, Object.assign({}, DEF, { rho })), eqq = [], hq = [];
  for (let i = 0; i < STD; i++) { const d = drawPath(ctx, i); for (let q = 0; q < ctx.Q; q++) { eqq.push(d.eq[3 * q] + d.eq[3 * q + 1] + d.eq[3 * q + 2]); hq.push(d.h[q]); } }
  out.rho[rho] = Object.assign(P({ rho }), { realised: corr(eqq, hq) });
}

// block length and AR-sieve: variance ratios of house paths (alpha fixed), plus P(renting wins)
const settings = [['1', { blockS: 1 }], ['4', { blockS: 4 }], ['8', { blockS: 8 }], ['12', { blockS: 12 }], ['16', { blockS: 16 }], ['24', { blockS: 24 }],
  ['ar-aic', { house: 'ar-aic' }], ['ar4', { house: 'ar4' }]];
out.vr = {};
for (const [key, opt] of settings) {
  const row = {};
  for (const Q of [67, 80]) {
    const ctx = mcContext(BASE, market, Object.assign({}, DEF, opt, { alphaFixed: true, quarters: Q }));
    const v = { 4: [], 8: [], 16: [] }, cum = [], runs = [], used = [];
    for (let i = 0; i < VR_PATHS; i++) {
      const d = drawPath(ctx, i), h = Array.from(d.h);
      for (const k of [4, 8, 16]) v[k].push(vr(h, k));
      cum.push(h.reduce((a, b) => a + b, 0));
      if (!opt.house) {
        let run = 1, best = 1; for (let t = 1; t < Q; t++) { run = d.ks[t] === (d.ks[t - 1] + 1) % ctx.TS ? run + 1 : 1; if (run > best) best = run; }
        runs.push(best); used.push(new Set(d.ks).size / ctx.TS);
      }
    }
    row[Q] = { vr4: mean(v[4]), vr8: mean(v[8]), vr16: mean(v[16]), spread: sd(cum), longest: runs.length ? mean(runs) : null, used: used.length ? mean(used) : null };
  }
  if (['8', '12', '16', 'ar-aic', 'ar4'].includes(key)) Object.assign(row, P(opt));
  out.vr[key] = row;
}
out.ar = { aic: market.mc.ar_sieve.aic, ar4: { p: 4, phi: market.mc.ar_sieve.ar4.phi } };
delete out.ar.aic.resid;

// single-flat risk: P at 0 / 5 / 10%, simulated dispersion, total house dispersion at the default
out.flat = {};
for (const s of [0, 0.05, 0.1]) out.flat[s] = P({ sigmaFlat: s });
{
  const ctx = mcContext(BASE, market, DEF), delta = calibrate(ctx), flat = [], total = [];
  for (let i = 0; i < STD; i++) { const r = runPath(ctx, delta, i); flat.push(r.flatLog); total.push(r.houseLog + r.flatLog); }
  out.flat.sim_sd = sd(flat); out.flat.total_sd = sd(total);
}
out.meta = { generated_from: market.meta.git_commit, pipeline_version: market.meta.pipeline_version, panel_end: market.meta.panel_end,
  seed: DEF.seed, standard: STD, precise: PRECISE, vr_paths: VR_PATHS };
process.stdout.write(JSON.stringify(out, (k, v) => (v instanceof Float64Array ? undefined : v), 1));
