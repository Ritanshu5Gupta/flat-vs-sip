// Shared by the Node tests: the canonical engine, the market data, and the calculator's defaults.
const fs = require('fs');
const path = require('path');

// Loaded as one function body (like a browser page's shared global scope), not a vm sandbox:
// top-level names inside a vm context are slow global lookups (measured ~40x slower), which would distort timings.
const web = f => fs.readFileSync(path.join(__dirname, '..', 'web', f), 'utf8');
const ctx = new Function(web('model_core.js') + '\n' + web('montecarlo.js') +
  '\nreturn { simulate, backtest, backtestAll, monthNum, monthStr, flagsBetween, marketValue,' +
  ' runMC, mcContext, drawPath, calibrate, runPath, summarize, pathRng, xoshiro128ss, splitmix32, normInv, lnA, sqrtA, MC_COUNTS };')();
const market = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'web', 'data', 'market.json'), 'utf8'));
const BASE = { price:1e7, dpPct:0.25, loanRate:0.08, tenure:20, appreciation:0.073, stamp:0.07, reg:0.01, buyBrok:0.01, legal:20000, procFee:0.0025, interiors:1e6,
  maint:2000, propTax:50000, repairs:20000, insurance:1888, costEsc:0.05, rent:20000, rentEsc:0.07, rentBrokMonths:1, depMonths:2, renterFurn:300000,
  equityRet:0.124, ter:0.0032, regime:'new', slab:0.312, claim80C:false, eqLTCG:0.13, ltcgExempt:125000, propLTCG:0.13, sellBrok:0.01, sec54:false, horizon:20, taxMode:'post' };
module.exports = { ...ctx, market, BASE };
