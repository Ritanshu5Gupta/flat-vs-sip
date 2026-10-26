// opts.paths (optional, each an array with one entry per month, month m at index m-1):
//   house, fund, rent, cpi: monthly growth as a decimal (0.005 = +0.5% that month)
//   loanRate: annual home-loan rate applying in that month (0.085). A change is a reset.
// opts.reset: 'tenure' (default; keep EMI, move the end date, capped at opts.maxTenureYears from start,
//   default 30) or 'emi' (keep the end date, recompute EMI). Either way EMI is forced up when it no
//   longer covers interest, so the balance never grows.
// Rent and running costs step once a year, as without paths: year y uses growth up to the end of year y-1.
// With no paths the arithmetic is exactly the calculator's.
function simulate(p, opts) {
  opts = opts || {};
  const P = opts.paths || {};
  const N = Math.round(p.horizon * 12);
  for (const k in P) if (P[k] && P[k].length < N) throw new Error('path ' + k + ' has ' + P[k].length + ' months, need ' + N);
  const loan = p.price * (1 - p.dpPct);
  let r = (P.loanRate ? P.loanRate[0] : p.loanRate) / 12;
  const n = Math.round(p.tenure * 12);
  let emi = loan <= 0 ? 0 : (r === 0 ? loan / n : loan * r * Math.pow(1 + r, n) / (Math.pow(1 + r, n) - 1));
  const emi0 = emi;
  let nEnd = n;                                        // month of the last instalment; a reset can move it
  const maxN = Math.round((opts.maxTenureYears || 30) * 12);
  const purchaseCosts = p.price * (p.stamp + p.reg + p.buyBrok) + p.legal;
  const acq = purchaseCosts + loan * p.procFee;
  const costBasisHouse = p.price + purchaseCosts;

  const needA = p.price * p.dpPct + acq + p.interiors;
  const deposit0 = p.depMonths * p.rent;
  const needB = deposit0 + p.rentBrokMonths * p.rent + p.renterFurn;
  const upfront = Math.max(needA, needB);

  const g = Math.pow(1 + (p.equityRet - p.ter), 1 / 12) - 1;
  const h = Math.pow(1 + p.appreciation, 1 / 12) - 1;
  const cum = a => { const c = [1]; for (let i = 0; i < N; i++) c.push(c[i] * (1 + a[i])); return c; };
  const H = P.house && cum(P.house), R = P.rent && cum(P.rent), C = P.cpi && cum(P.cpi);

  let bal = loan, fundA = upfront - needA, basisA = fundA, fundB = upfront - needB, basisB = fundB;
  let deposit = deposit0, yInt = 0, yPrin = 0, totalInterest = 0, totalTaxBenefit = 0;
  let rentPaid = 0, ownCosts = 0;
  const flows = [-upfront];
  const yearly = [];
  const record = (m) => {
    const L = liquidate(p, m, h, bal, fundA, basisA, fundB, basisB, deposit, costBasisHouse, H ? p.price * H[m] : undefined);
    yearly.push(Object.assign({ year: m / 12 }, L));
  };
  const annuity = (left) => r === 0 ? bal / left : bal * r * Math.pow(1 + r, left) / (Math.pow(1 + r, left) - 1);
  record(0);
  let yCostA = 0, yCostB = 0;
  const yearCosts = [];

  for (let m = 1; m <= N; m++) {
    const y = Math.ceil(m / 12), k = ((m - 1) % 12) + 1;
    const esc = C ? C[12 * (y - 1)] : Math.pow(1 + p.costEsc, y - 1);
    if (P.loanRate && m > 1 && P.loanRate[m - 1] / 12 !== r) {
      r = P.loanRate[m - 1] / 12;
      if (bal > 0.005) {
        const done = m - 1;
        if (opts.reset === 'emi') {
          emi = annuity(Math.max(1, nEnd - done));
        } else if (emi > bal * r) {
          const need = r === 0 ? bal / emi : -Math.log(1 - bal * r / emi) / Math.log(1 + r);
          nEnd = done + Math.ceil(need - 1e-9);
          if (nEnd > maxN) { nEnd = Math.max(maxN, done + 1); emi = annuity(nEnd - done); }
        } else {                                       // EMI below interest: force it up to finish by the cap
          nEnd = Math.max(maxN, done + 1); emi = annuity(nEnd - done);
        }
      }
    }
    // Person A
    let emiPaid = 0;
    if (bal > 0.005 && m <= nEnd) {
      const interest = bal * r;
      let principal = emi - interest;
      if (principal > bal) principal = bal;
      emiPaid = interest + principal;
      bal -= principal;
      yInt += interest; yPrin += principal; totalInterest += interest;
    }
    let costA = emiPaid + p.maint * esc;
    if (k === 12) {
      costA += (p.propTax + p.repairs + p.insurance) * esc;
      if (p.regime === 'old') {
        const benefit = p.slab * (Math.min(yInt, 200000) + (p.claim80C ? Math.min(yPrin, 150000) : 0));
        costA -= benefit; totalTaxBenefit += benefit;
      }
      yInt = 0; yPrin = 0;
    }
    ownCosts += costA - emiPaid;
    // Person B
    const rentNow = R ? p.rent * R[12 * (y - 1)] : p.rent * Math.pow(1 + p.rentEsc, y - 1);
    let costB = rentNow;
    rentPaid += rentNow;
    if (k === 1 && y > 1) {
      const target = p.depMonths * rentNow;
      costB += target - deposit; deposit = target;
    }
    // equal budget: whoever spends less invests the difference
    const budget = Math.max(costA, costB);
    const sA = budget - costA, sB = budget - costB;
    const gm = P.fund ? P.fund[m - 1] : g;
    fundA = fundA * (1 + gm) + sA; basisA += sA;
    fundB = fundB * (1 + gm) + sB; basisB += sB;
    flows.push(-budget);
    yCostA += costA; yCostB += costB;
    if (k === 12) { yearCosts.push({ year: y, a: yCostA, b: yCostB }); yCostA = 0; yCostB = 0; }
    if (m % 12 === 0) record(m);
  }
  if (N % 12 !== 0) record(N);
  const end = yearly[yearly.length - 1];
  const totalIn = -flows.reduce((s, x) => s + x, 0);
  const mode = p.taxMode === 'pre' ? 'pre' : 'post';
  const aNet = mode === 'pre' ? end.aPre : end.aNet;
  const bNet = mode === 'pre' ? end.bPre : end.bNet;
  let xa = null, xb = null;
  if (!opts.fast) {
    const fa = flows.slice(); fa[fa.length - 1] += aNet; xa = xirr(fa);
    const fb = flows.slice(); fb[fb.length - 1] += bNet; xb = xirr(fb);
  }
  return { emi: emi0, loan, acq, upfront, needA, needB, totalInterest, totalTaxBenefit,
    rentPaid, ownCosts, yearly, yearCosts, end, aNet, bNet, gap: bNet - aNet, xa, xb, mode, totalIn, loanEndMonth: nEnd };
}

function liquidate(p, m, h, bal, fundA, basisA, fundB, basisB, deposit, costBasisHouse, houseAt) {
  const houseV = houseAt !== undefined ? houseAt : p.price * Math.pow(1 + h, m);
  const saleCost = houseV * p.sellBrok;
  const propGain = houseV - saleCost - costBasisHouse;
  const propTax = p.sec54 ? 0 : Math.max(0, propGain) * p.propLTCG;
  const eqTax = (f, b) => Math.max(0, f - b - p.ltcgExempt) * p.eqLTCG;
  const taxA = eqTax(fundA, basisA), taxB = eqTax(fundB, basisB);
  return {
    houseV, saleCost, propTax, bal, fundA, taxA, fundB, taxB, deposit,
    aNet: houseV - saleCost - propTax - bal + fundA - taxA,
    bNet: fundB - taxB + deposit,
    aPre: houseV - bal + fundA,
    bPre: fundB + deposit,
  };
}

function xirr(flows) {
  const npv = (r) => { let s = 0, d = 1; for (let i = 0; i < flows.length; i++) { s += flows[i] / d; d *= 1 + r; } return s; };
  let lo = -0.99 / 12, hi = 0.1;
  let flo = npv(lo), fhi = npv(hi);
  if (flo * fhi > 0) return null;
  for (let i = 0; i < 100; i++) {
    const mid = (lo + hi) / 2, fm = npv(mid);
    if (flo * fm <= 0) { hi = mid; fhi = fm; } else { lo = mid; flo = fm; }
  }
  return Math.pow(1 + (lo + hi) / 2, 12) - 1;
}

function breakEvenAppreciation(p) {
  const gapAt = (a) => simulate(Object.assign({}, p, { appreciation: a }), { fast: true }).gap;
  let lo = -0.05, hi = 0.30, glo = gapAt(lo), ghi = gapAt(hi);
  if (glo * ghi > 0) return null;
  for (let i = 0; i < 50; i++) {
    const mid = (lo + hi) / 2, gm = gapAt(mid);
    if (glo * gm <= 0) { hi = mid; ghi = gm; } else { lo = mid; glo = gm; }
  }
  return (lo + hi) / 2;
}

// ---- Backtest: replay real monthly paths from market.json ----

const BACKTEST_DEFAULTS = {
  entryMode: 'same flat',   // or 'same deal': user's price and rent used as-is at the start date
  strict: false,            // only windows where no series used has proxy or fallback months
  spread: null,             // loan rate = repo-based EBLR + spread; null = market.json's default
  reset: 'tenure', maxTenureYears: 30,
  rent: 'historical', loan: 'historical', costs: 'historical',   // or 'fixed': use the calculator's rate
  fund: 'fund',             // or 'fund_reg' (regular plan throughout)
};
const SCALED_COSTS = ['maint', 'propTax', 'repairs', 'insurance', 'legal', 'interiors', 'renterFurn'];
const NOT_STRICT = ['proxy', 'fallback'];   // approximation (pre-2019 loan rates) is a modelling rule, so allowed

const monthNum = s => +s.slice(0, 4) * 12 + (+s.slice(5, 7) - 1);
const monthStr = n => Math.floor(n / 12) + '-' + String(n % 12 + 1).padStart(2, '0');

function marketValue(market, name, n) {
  const s = market.series[name];
  const v = s.values[n - monthNum(s.start)];
  return v === undefined ? null : v;
}

function marketLast(market, name) {
  const s = market.series[name];
  return monthNum(s.start) + s.values.length - 1;
}

function flagsBetween(market, name, from, to) {
  const counts = {};
  for (const [flag, a, b] of market.meta.series[name].flags) {
    const lo = Math.max(from, monthNum(a)), hi = Math.min(to, monthNum(b));
    if (hi >= lo) counts[flag] = (counts[flag] || 0) + hi - lo + 1;
  }
  return counts;
}

function backtestSeries(o) {
  const used = ['house_idx', o.fund, 'cpi'];
  if (o.rent === 'historical' || o.entryMode === 'same flat') used.push('rent_idx');
  if (o.loan === 'historical') used.push('loan_rate');
  return used;
}

// One start month. Returns null when the data doesn't cover the window (or strict mode rules it out).
function backtest(params, market, startMonth, horizon, options) {
  const o = Object.assign({}, BACKTEST_DEFAULTS, options);
  const N = Math.round(horizon * 12), s = monthNum(startMonth);
  const used = backtestSeries(o);
  for (const name of used) {
    for (let t = s; t <= s + N; t++) if (marketValue(market, name, t) === null) return null;
    if (o.strict && NOT_STRICT.some(f => flagsBetween(market, name, s, s + N)[f])) return null;
  }
  const v = (name, t) => marketValue(market, name, t);
  const growth = name => { const a = []; for (let m = 1; m <= N; m++) a.push(v(name, s + m) / v(name, s + m - 1) - 1); return a; };
  const paths = { house: growth('house_idx'), fund: growth(o.fund) };
  if (o.rent === 'historical') paths.rent = growth('rent_idx');
  if (o.costs === 'historical') paths.cpi = growth('cpi');
  if (o.loan === 'historical') {
    const shift = (o.spread == null ? market.meta.loan_rate.spread : o.spread) - market.meta.loan_rate.spread;
    paths.loanRate = [];
    for (let m = 1; m <= N; m++) paths.loanRate.push(v('loan_rate', s + m) + shift);
  }
  const q = Object.assign({}, params, { horizon });
  if (o.entryMode === 'same flat') {
    const ratio = name => v(name, s) / v(name, marketLast(market, name));
    q.price *= ratio('house_idx');
    q.rent *= ratio('rent_idx');
    const kc = ratio('cpi');
    for (const c of SCALED_COSTS) q[c] *= kc;
  }
  const res = simulate(q, { fast: true, paths, reset: o.reset, maxTenureYears: o.maxTenureYears });
  const defl = mm => v('cpi', s + mm) / v('cpi', s);
  const coverage = {};
  for (const name of used) coverage[name] = flagsBetween(market, name, s, s + N);
  return {
    start: startMonth, end: monthStr(s + N), horizon, inputs: q,
    aNet: res.aNet, bNet: res.bNet, gap: res.gap,
    aReal: res.aNet / defl(N), bReal: res.bNet / defl(N), gapReal: res.gap / defl(N),
    deflator: res.yearly.map(y => defl(Math.round(y.year * 12))),
    yearly: res.yearly, yearCosts: res.yearCosts, loanEndMonth: res.loanEndMonth, coverage, sim: res,
  };
}

// Every start month with a complete window. Win rate always comes with the number of independent
// (non-overlapping) windows: greedily, the first valid start, then the next one at least a full horizon later.
function backtestAll(params, market, horizon, options) {
  const o = Object.assign({}, BACKTEST_DEFAULTS, options);
  const used = backtestSeries(o);
  const first = Math.max(...used.map(n => monthNum(market.series[n].start)));
  const last = Math.min(...used.map(n => marketLast(market, n)));
  const N = Math.round(horizon * 12), results = [];
  for (let t = first; t + N <= last; t++) {
    const r = backtest(params, market, monthStr(t), horizon, o);
    if (r) results.push(r);
  }
  let independent = 0, next = -Infinity;
  for (const r of results) if (monthNum(r.start) >= next) { independent++; next = monthNum(r.start) + N; }
  return { results, n: results.length, bWins: results.filter(r => r.bNet > r.aNet).length, independent };
}
