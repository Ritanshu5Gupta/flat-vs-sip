// Runs the canonical engine (web/model_core.js) on a JSON list of cases from stdin; prints final A and B.
// Each case: { p: inputs, paths?: {house, fund, rent, cpi, loanRate}, reset?, maxTenureYears? }. Used by tests/test_parity.py.
const fs = require('fs');
const { simulate } = require('./engine.js');

const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(cases.map(c => {
  const s = simulate(Object.assign({}, c.p, { taxMode: 'post' }), { fast: true, paths: c.paths, reset: c.reset, maxTenureYears: c.maxTenureYears });
  return { aNet: s.aNet, bNet: s.bNet, loanEndMonth: s.loanEndMonth };
})));
