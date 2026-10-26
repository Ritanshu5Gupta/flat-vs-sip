// Monte Carlo checks (design §12). Run: node --test "tests/*.test.js"
const test = require('node:test');
const assert = require('node:assert');
const { runMC, simulate, backtest, xoshiro128ss, normInv, lnA, sqrtA, MC_COUNTS, market, BASE } = require('./engine.js');

const CASES = {
  'base case (20y)': {},
  'old regime + 80C, 12y, 15y loan': { regime: 'old', claim80C: true, horizon: 12, tenure: 15 },
  'horizon 5': { horizon: 5 },
  'horizon 30': { horizon: 30 },
  'tenure 25 > horizon 12': { tenure: 25, horizon: 12 },
  'zero loan rate': { loanRate: 0 },
  'on paper': { taxMode: 'pre' },
};

test('zero volatility: every path equals the calculator to the rupee', () => {
  for (const [name, over] of Object.entries(CASES)) {
    const p = Object.assign({}, BASE, over), calc = simulate(p, { fast: true });
    const s = runMC(p, market, { n: 3, zeroShocks: true });
    for (const [k, v] of [['A', calc.aNet], ['B', calc.bNet]]) {
      assert.ok(Math.abs(s[k].p5 - v) < 1 && Math.abs(s[k].p95 - v) < 1, `${name} ${k}: MC ${s[k].p5}..${s[k].p95} vs calculator ${v}`);
    }
  }
});

test('median simulated CAGR equals the input: exactly in Precise, within sampling error in Standard', () => {
  const s = runMC(BASE, market, { n: MC_COUNTS.precise }), std = runMC(BASE, market, { n: MC_COUNTS.standard });
  for (const k of ['eq', 'house', 'rent', 'cpi']) {
    assert.ok(Math.abs(s.growth[k].median - s.growth[k].target) < 1e-8, `${k}: Precise median ${s.growth[k].median} vs input ${s.growth[k].target}`);
    assert.ok(Math.abs(std.growth[k].median - std.growth[k].target) < 0.006, `${k}: Standard median ${std.growth[k].median} vs input ${std.growth[k].target}`);
  }
  assert.ok(Math.abs(s.growth.eq.target - (BASE.equityRet - BASE.ter)) < 1e-12 && Math.abs(s.growth.house.target - BASE.appreciation) < 1e-12);
});

test('same seed and count give identical results; another seed differs', () => {
  const a = runMC(BASE, market, { n: 600 }), b = runMC(BASE, market, { n: 600 }), c = runMC(BASE, market, { n: 600, seed: 7 });
  assert.deepStrictEqual(Array.from(a.gaps), Array.from(b.gaps));
  assert.notDeepStrictEqual(Array.from(a.gaps), Array.from(c.gaps));
});

test('Standard is an exact prefix of Precise, and chunked refinement ends where it should', () => {
  const std = runMC(BASE, market, { n: MC_COUNTS.standard });
  let at2000 = null;
  const pre = runMC(BASE, market, { n: MC_COUNTS.precise }, s => { if (s.n === MC_COUNTS.standard) at2000 = s; });
  assert.ok(at2000, 'no chunk at 2,000 paths');
  assert.deepStrictEqual(Array.from(at2000.gaps), Array.from(std.gaps));
  assert.strictEqual(at2000.P, std.P);
  assert.strictEqual(pre.n, MC_COUNTS.precise);
  assert.deepStrictEqual(pre.delta, std.delta);   // both calibrated on the first 10,000 paths
});

test('side runs reusing the main calibration match their own calibration', () => {
  const main = runMC(BASE, market, { n: 300 });
  const p = Object.assign({}, BASE, { equityRet: 0.144, appreciation: 0.053, rentEsc: 0.08, loanRate: 0.085 });
  const own = runMC(p, market, { n: 300 }), reused = runMC(p, market, { n: 300, delta: main.delta });
  assert.deepStrictEqual(Array.from(reused.gaps).map(x => Math.round(x)), Array.from(own.gaps).map(x => Math.round(x)));
});

test('historical replay (pools in order, no resampling) reproduces the backtest to the rupee', () => {
  for (const [start, years] of [['2011-05', 10], ['2013-08', 12], ['2009-08', 15]]) {
    const p = Object.assign({}, BASE, { horizon: years });
    const mc = runMC(p, market, { n: 1, mode: 'replay', replayStart: start });
    const bt = backtest(BASE, market, start, years, { entryMode: 'same deal' });
    assert.ok(Math.abs(mc.A.p50 - bt.aNet) < 1, `${start}: A ${mc.A.p50} vs backtest ${bt.aNet}`);
    assert.ok(Math.abs(mc.B.p50 - bt.bNet) < 1, `${start}: B ${mc.B.p50} vs backtest ${bt.bNet}`);
  }
});

test('random numbers: xoshiro128** definition, arithmetic-only normals', () => {
  assert.strictEqual(xoshiro128ss(1, 2, 3, 4)(), 11520);              // rotl(2*5, 7) * 9, straight from the definition
  for (const [p, z] of [[0.5, 0], [0.975, 1.959963984540054], [0.001, -3.090232306167814], [1e-9, -5.997807015007686]]) {
    assert.ok(Math.abs(normInv(p) - z) < 2e-8 * Math.max(1, Math.abs(z)), `normInv(${p})`);
  }
  for (const x of [1e-10, 0.3, 1, 2.5, 1e6]) assert.ok(Math.abs(lnA(x) - Math.log(x)) < 1e-14 * Math.max(1, Math.abs(Math.log(x))));
  for (const x of [1e-10, 0.3, 2, 9, 1e8]) assert.ok(Math.abs(sqrtA(x) - Math.sqrt(x)) <= 1e-15 * Math.sqrt(x));
});

test('repo stays inside its bounds and the loan follows it', () => {
  const s = runMC(BASE, market, { n: 300 });
  const [lo, hi] = market.mc.repo.bounds, spread = BASE.loanRate - market.mc.repo.latest;
  for (const d of s.drivers.filter(d => d.name === 'Average loan rate')) {
    assert.ok(d.medWin >= lo + spread - 1e-12 && d.medWin <= hi + spread + 1e-12);
  }
});
