// Backtest checks on the real data in web/data/market.json. Run: node --test "tests/*.test.js"
const test = require('node:test');
const assert = require('node:assert');
const { backtest, backtestAll, simulate, market, BASE } = require('./engine.js');

const PROTOTYPE = { entryMode: 'same deal', rent: 'fixed', loan: 'fixed', costs: 'fixed', fund: 'fund_reg' };

test('reproduces the prototype: renting ahead in 25/25 15-year and 61/85 10-year windows', () => {
  const r15 = backtestAll(BASE, market, 15, PROTOTYPE), r10 = backtestAll(BASE, market, 10, PROTOTYPE);
  assert.deepStrictEqual([r15.bWins, r15.n, r10.bWins, r10.n], [25, 25, 61, 85]);
  assert.strictEqual(r15.results[0].start, '2009-02');
  assert.strictEqual(r10.results.at(-1).start, '2016-02');
});

test('win rates rest on one independent window at 10 and 15 years', () => {
  assert.strictEqual(backtestAll(BASE, market, 15, {}).independent, 1);
  assert.strictEqual(backtestAll(BASE, market, 10, {}).independent, 1);
  assert.strictEqual(backtestAll(BASE, market, 5, {}).independent, 3);   // Feb 2009, Feb 2014, Feb 2019
});

test('fixed everything + same deal equals the calculator run on the real house and fund paths only', () => {
  const r = backtest(BASE, market, '2012-03', 10, PROTOTYPE);
  const s = simulate(Object.assign({}, BASE, { horizon: 10 }), { fast: true, paths: { house: growthOf('house_idx', '2012-03', 120), fund: growthOf('fund_reg', '2012-03', 120) } });
  assert.strictEqual(r.aNet, s.aNet);
  assert.strictEqual(r.bNet, s.bNet);
});

test('same flat scales price, rent and costs to the start date', () => {
  const r = backtest(BASE, market, '2009-02', 10, {});
  const at = (name, m) => market.series[name].values[monthIndex(m) - monthIndex(market.series[name].start)];
  const last = name => market.series[name].values.at(-1);
  assert.ok(Math.abs(r.inputs.price - 1e7 * at('house_idx', '2009-02') / last('house_idx')) < 1e-6);
  assert.ok(Math.abs(r.inputs.rent - 20000 * at('rent_idx', '2009-02') / last('rent_idx')) < 1e-9);
  assert.ok(Math.abs(r.inputs.maint - 2000 * at('cpi', '2009-02') / last('cpi')) < 1e-9);
  assert.strictEqual(r.inputs.stamp, BASE.stamp);   // percentages are not scaled
});

test('strict mode drops windows with proxy, fallback or approximation months', () => {
  assert.strictEqual(backtest(BASE, market, '2010-06', 5, { strict: true, loan: 'fixed' }), null);    // rent proxy, cpi fallback before 2011
  assert.ok(backtest(BASE, market, '2011-01', 5, { strict: true, loan: 'fixed' }));
  assert.strictEqual(backtestAll(BASE, market, 10, { strict: true }).n, 0);                          // loan rate is an approximation before Oct 2019
  assert.ok(backtestAll(BASE, market, 5, { strict: true }).n > 0);
});

test('real values are deflated by chained CPI to start-month rupees', () => {
  const r = backtest(BASE, market, '2015-01', 10, {});
  const k = market.series.cpi;
  const defl = k.values[monthIndex('2025-01') - monthIndex(k.start)] / k.values[monthIndex('2015-01') - monthIndex(k.start)];
  assert.ok(Math.abs(r.aReal - r.aNet / defl) < 1e-6 && Math.abs(r.bReal - r.bNet / defl) < 1e-6);
});

function monthIndex(s) { return +s.slice(0, 4) * 12 + (+s.slice(5, 7) - 1); }
function growthOf(name, start, N) {
  const s = market.series[name], i = monthIndex(start) - monthIndex(s.start), out = [];
  for (let m = 1; m <= N; m++) out.push(s.values[i + m] / s.values[i + m - 1] - 1);
  return out;
}
