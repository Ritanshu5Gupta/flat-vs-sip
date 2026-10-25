// Golden-output tests: lock the calculator's numbers so engine changes can't shift them silently.
// Run:        node --test "tests/*.test.js"
// Regenerate: UPDATE_GOLDEN=1 node --test "tests/*.test.js"   (needs the owner's approval, stated in the commit message)
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const WEB = path.join(__dirname, '..', 'web');
const GOLDEN = path.join(__dirname, 'golden.json');

// Load the engine the page actually runs: its inline copy if it still has one, else the script file it references.
function loadEngine() {
  const html = fs.readFileSync(path.join(WEB, 'index.html'), 'utf8');
  const inline = (html.match(/<script>([\s\S]*?)<\/script>/) || [, ''])[1];
  let src = inline.slice(0, inline.indexOf('\nconst DEFAULTS'));
  let from = 'inline script in web/index.html';
  if (!src.includes('function simulate')) {
    assert.match(html, /<script src="model_core\.js"><\/script>/, 'page has neither an inline engine nor <script src="model_core.js">');
    src = fs.readFileSync(path.join(WEB, 'model_core.js'), 'utf8');
    from = 'web/model_core.js';
  }
  const ctx = {};
  vm.runInNewContext(src + '\nthis.simulate = simulate; this.breakEvenAppreciation = breakEvenAppreciation;', ctx);
  return { ...ctx, from };
}

// Copy of the page's DEFAULTS at the time the goldens were recorded.
const BASE = { price:1e7, dpPct:0.25, loanRate:0.08, tenure:20, appreciation:0.073, stamp:0.07, reg:0.01, buyBrok:0.01, legal:20000, procFee:0.0025, interiors:1e6,
  maint:2000, propTax:50000, repairs:20000, insurance:1888, costEsc:0.05, rent:20000, rentEsc:0.07, rentBrokMonths:1, depMonths:2, renterFurn:300000,
  equityRet:0.124, ter:0.0032, regime:'new', slab:0.312, claim80C:false, eqLTCG:0.13, ltcgExempt:125000, propLTCG:0.13, sellBrok:0.01, sec54:false, horizon:20, taxMode:'post' };

const SCENARIOS = {
  'base case': {},
  'preset: spreadsheet': { rentEsc:0.10, renterFurn:0, insurance:0 },
  'preset: cautious market': { equityRet:0.10, appreciation:0.06 },
  'preset: property boom': { appreciation:0.10, rentEsc:0.08 },
  'old regime + 80C, 12y horizon, 15y loan': { regime:'old', claim80C:true, horizon:12, tenure:15 },
  'horizon 1 year': { horizon:1 },
  'horizon 30, beyond 20y loan': { horizon:30 },
  'partial final year (7.5y)': { horizon:7.5 },
  'no loan (100% down)': { dpPct:1 },
  'zero loan rate': { loanRate:0 },
  'Sec 54 + high rent, A invests surplus': { sec54:true, rent:60000, horizon:25 },
};

function snapshot(eng, p) {
  const out = { yearly: null };
  for (const mode of ['post', 'pre']) {
    const q = Object.assign({}, p, { taxMode: mode });
    const s = eng.simulate(q);
    out[mode] = { aNet: s.aNet, bNet: s.bNet, xa: s.xa, xb: s.xb, breakEven: eng.breakEvenAppreciation(q) };
    out.yearly = s.yearly.map(y => ({ year: y.year, aNet: y.aNet, bNet: y.bNet, aPre: y.aPre, bPre: y.bPre }));
  }
  return out;
}

// Relative tolerance 1e-9: ₹0.01 on ₹1 Cr. Allows last-bit float noise, catches any real change.
function close(actual, expected, where) {
  if (expected === null || actual === null) return assert.strictEqual(actual, expected, where);
  if (typeof expected === 'object') {
    assert.deepStrictEqual(Object.keys(actual).sort(), Object.keys(expected).sort(), where);
    for (const k in expected) close(actual[k], expected[k], where + '.' + k);
    return;
  }
  const tol = 1e-9 * Math.max(1, Math.abs(expected));
  assert.ok(Math.abs(actual - expected) <= tol, `${where}: got ${actual}, golden ${expected}`);
}

const eng = loadEngine();
const results = {};
for (const [name, over] of Object.entries(SCENARIOS)) results[name] = snapshot(eng, Object.assign({}, BASE, over));

if (process.env.UPDATE_GOLDEN) {
  fs.writeFileSync(GOLDEN, JSON.stringify({ engine: eng.from, scenarios: results }, null, 1) + '\n');
  test('golden file regenerated', () => {});
} else {
  const golden = JSON.parse(fs.readFileSync(GOLDEN, 'utf8')).scenarios;
  test('golden covers every scenario', () => assert.deepStrictEqual(Object.keys(results).sort(), Object.keys(golden).sort()));
  for (const name of Object.keys(golden))
    test(`${name} (engine: ${eng.from})`, () => close(results[name], golden[name], name));
  test('base case matches the documented ₹3.6750 / ₹6.9395 Cr', () => {
    assert.strictEqual((results['base case'].post.aNet / 1e7).toFixed(4), '3.6750');
    assert.strictEqual((results['base case'].post.bNet / 1e7).toFixed(4), '6.9395');
  });
}
