function simulate(p, opts) {
  opts = opts || {};
  const N = Math.round(p.horizon * 12);
  const loan = p.price * (1 - p.dpPct);
  const r = p.loanRate / 12;
  const n = Math.round(p.tenure * 12);
  const emi = loan <= 0 ? 0 : (r === 0 ? loan / n : loan * r * Math.pow(1 + r, n) / (Math.pow(1 + r, n) - 1));
  const purchaseCosts = p.price * (p.stamp + p.reg + p.buyBrok) + p.legal;
  const acq = purchaseCosts + loan * p.procFee;
  const costBasisHouse = p.price + purchaseCosts;

  const needA = p.price * p.dpPct + acq + p.interiors;
  const deposit0 = p.depMonths * p.rent;
  const needB = deposit0 + p.rentBrokMonths * p.rent + p.renterFurn;
  const upfront = Math.max(needA, needB);

  const g = Math.pow(1 + (p.equityRet - p.ter), 1 / 12) - 1;
  const h = Math.pow(1 + p.appreciation, 1 / 12) - 1;

  let bal = loan, fundA = upfront - needA, basisA = fundA, fundB = upfront - needB, basisB = fundB;
  let deposit = deposit0, yInt = 0, yPrin = 0, totalInterest = 0, totalTaxBenefit = 0;
  let rentPaid = 0, ownCosts = 0;
  const flows = [-upfront];
  const yearly = [];
  const record = (m) => {
    const L = liquidate(p, m, h, bal, fundA, basisA, fundB, basisB, deposit, costBasisHouse);
    yearly.push(Object.assign({ year: m / 12 }, L));
  };
  record(0);
  let yCostA = 0, yCostB = 0;
  const yearCosts = [];

  for (let m = 1; m <= N; m++) {
    const y = Math.ceil(m / 12), k = ((m - 1) % 12) + 1;
    const esc = Math.pow(1 + p.costEsc, y - 1);
    // Person A
    let emiPaid = 0;
    if (bal > 0.005 && m <= n) {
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
    const rentNow = p.rent * Math.pow(1 + p.rentEsc, y - 1);
    let costB = rentNow;
    rentPaid += rentNow;
    if (k === 1 && y > 1) {
      const target = p.depMonths * rentNow;
      costB += target - deposit; deposit = target;
    }
    // equal budget: whoever spends less invests the difference
    const budget = Math.max(costA, costB);
    const sA = budget - costA, sB = budget - costB;
    fundA = fundA * (1 + g) + sA; basisA += sA;
    fundB = fundB * (1 + g) + sB; basisB += sB;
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
  return { emi, loan, acq, upfront, needA, needB, totalIn, totalInterest, totalTaxBenefit,
    rentPaid, ownCosts, yearly, yearCosts, end, aNet, bNet, gap: bNet - aNet, xa, xb, mode };
}

function liquidate(p, m, h, bal, fundA, basisA, fundB, basisB, deposit, costBasisHouse) {
  const houseV = p.price * Math.pow(1 + h, m);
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

