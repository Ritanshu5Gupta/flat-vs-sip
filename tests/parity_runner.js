// Runs the canonical engine (web/model_core.js) on a JSON list of inputs from stdin; prints final A and B.
// Used by tests/test_parity.py.
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ctx = {};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '..', 'web', 'model_core.js'), 'utf8') + '\nthis.simulate = simulate;', ctx);
const inputs = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(inputs.map(p => {
  const s = ctx.simulate(Object.assign({}, p, { taxMode: 'post' }), { fast: true });
  return { aNet: s.aNet, bNet: s.bNet };
})));
