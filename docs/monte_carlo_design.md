# Monte Carlo page: design (revision 3, implemented in Phase 6b)

Status: **approved by the owner (revision 2) and implemented** in `web/montecarlo.js`, `web/montecarlo.worker.js` and `web/montecarlo.html`.

**Provenance (rule E).** Every measured figure in this document sits inside a generated block (HTML comment markers `generated:begin` / `generated:end`) and is written by `python -m pipeline.mc.design_report`:
- **Data statistics** come from `pipeline/mc/estimate.py`.
- **Simulation figures** come from the committed JS simulator, run through Node by `pipeline/mc/report.js`.

`tests/test_design_doc.py` fails if this document differs from what the code produces. Prose outside the markers states decisions and reads the tables; it does not carry its own measurements.

<!-- generated:begin meta -->
Figures generated from `market.json` built at commit `3d7585a` (pipeline 0.5.0, data to 2026-10); simulations: seed 20261026, 2,000 paths per sensitivity (Standard), 10,000 for the base case (Precise), 4,000 house-only paths per variance-ratio row, calculator defaults with a 20-year horizon.
<!-- generated:end meta -->

Notation: log changes $x_t = \ln(P_t/P_{t-1})$. "Annual" means ×12 (monthly) or ×4 (quarterly) for means, ×√12 or ×√4 for volatilities. A "quarter" for the slow pool is a **3-month block ending at a BIS mid-quarter month** (Feb/May/Aug/Nov). That is where each published BIS value sits, and how the panel's monthly house series spreads each quarterly change, which lets the historical-replay test match the backtest exactly.

## 0. Decisions

| # | Decision | As implemented |
|---|---|---|
| 1 | Means | Each driver anchored on the user's calculator input in log space, then **median-calibrated on the first 10,000 paths** so the median simulated CAGR equals the input (exactly in Precise). History supplies only shape. History-anchored mode exists in code (not exposed on the page). |
| 2 | Path generator | Two-pool stationary block bootstrap: pool E (equity, monthly, expected block 6 months); pool S (de-smoothed house, deseasonalised rent and CPI, monthly Δrepo, as joint quarterly blocks, expected block **12 quarters**). Pools drawn independently. |
| 2a | Pool S window | 67 blocks, the earliest including proxy/fallback rent and CPI (used for shape only). |
| 3 | Property | Geltner de-smoothing, α drawn per path from N(α̂, SE²) clipped to [0, 0.6]; single-flat risk 5%/yr default, slider 0–10%. |
| 4 | Equity history | Not extended to 2000 (the secondary series isn't ingested). |
| 5 | Rent and CPI | Deseasonalised monthly, aggregated to blocks, bootstrapped jointly with house and repo. |
| 6 | Loan rate | Monthly repo changes bootstrapped inside pool S, demeaned; reflecting bounds 3.5%–9.5%; loan = repo at the previous quarter end + user spread; engine reset rules unchanged. |
| 7 | Parameter uncertainty | Drift fixed at the user's input; α drawn per path; equity↔slow-pool correlation 0, with a −0.3 / 0 / +0.3 sensitivity (§8a) surfaced in the limitations. |
| 8 | Outputs | P(renting wins) ± SE and median gap; equity × house drift grid; one-way strip (rent ±1 pt, loan spread ±0.5 pt); fan charts; gap distribution; expected shortfall both ways; driver tornado; nominal and real. |
| 9 | Reproducibility | Fixed counts: Standard 2,000 / Precise 10,000; chunks of 500; per-path xoshiro128** streams seeded by SplitMix32; integer block decisions; arithmetic-only normals. |
| 10 | Validation | Zero volatility = calculator; median = input; seed and prefix reproducibility; historical replay = backtest; this document = code output. |

## 1. What the data can and cannot support

<!-- generated:begin data-series -->
| Series | n | Mean (ann.) | Vol (ann.) | Notes |
|---|---|---|---|---|
| Equity (fund NAV, monthly log) | 246 | 9.7% (SE 4.6%) | 20.6% | skew -0.95, excess kurtosis 5.49, worst month -30.7%, max drawdown -55%; AC(1) 0.02, AC(1) of x² 0.14, Ljung–Box Q(6) on x² 14.4 (5% critical 12.6); 2008–09 = 36% of the sum of squares |
| House (BIS, quarterly log, published points) | 68 | 9.1% | 4.4% | AC(1..4) 0.33, 0.43, 0.50, 0.52 (SE 0.12); 9 falling quarters (worst -1.25%); annual (Feb→Feb) vol 6.8% |
| Rent (monthly log, 2011+) | 189 | 4.7% | 1.6% raw / 1.1% deseasonalised | month dummies explain 47% of monthly variance; YoY AC(12) 0.78 |
| CPI urban (monthly log, 2011+) | 189 | 5.2% | 2.1% / 1.5% | month dummies explain 46%; YoY corr with rent 0.65; quarterly rent-on-CPI slope 0.13, R² 0.05 |
| Repo (quarter-end changes) | 101 | — | 0.88 pts/yr | 50% of quarters unchanged; AC(1) of changes 0.43; range 4.0%–9.0% |
<!-- generated:end data-series -->

<!-- generated:begin data-correlations -->
On the 67 quarterly blocks the simulator uses: equity ↔ house 0.10 observed, 0.11 de-smoothed; equity ↔ Δrepo 0.19; house (de-smoothed) ↔ Δrepo 0.13. Standard error of a correlation near zero ≈ 0.12.
<!-- generated:end data-correlations -->

What these tables imply:
- **Equity:** shape is well identified; the mean is not (its standard error is several points a year).
- **House:** shape is weakly identified: one cycle, a smoothed index, never an annual fall.
- **Cross-correlations:** none clearly distinguishable from zero.
- **Independent history:** about one or two windows for a 10-year question.

The simulation recombines this one history under stated assumptions; it cannot create independent evidence.

## 2. Drift anchoring

**Step 1, mean-log anchoring.** For driver $k$ with historical log changes $x_{k,t}$ (sample mean $\bar x_k$) and user rate $R_k$:
$$\tilde x_{k,t} = x_{k,t} - \bar x_k + \frac{\ln(1+R_k)}{h},\qquad h\in\{12, 4\}.$$
The circular stationary bootstrap draws every observation with probability $1/T$, so the **mean** horizon log growth equals $\ln(1+R_k)$ per year.

**Step 2, median calibration.** The median of a sum equals its mean only if the sum is symmetric. After generating the driver paths and before running the engine, each driver is shifted by a constant per period:
$$\delta_k = \frac{\ln(1+R_k)\,N/h - \operatorname{median}_{i\le 10000}\sum_{t\le N}\tilde x^{(i)}_{k,t}}{N}.$$
Shape is untouched, and the zero-volatility limit still equals the calculator.

The median is taken over the **first 10,000 paths in both quality settings** (owner's decision, Phase 7), so Standard is still an exact prefix of Precise. The consequence:
- **Precise:** the median equals the input exactly.
- **Standard:** its 2,000 paths are a subset, so its median differs from the input by sampling error (a few tenths of a point for equity), as its stated ±1-point precision implies.
- **Cost:** the calibration only needs each path's growth totals, so it stops each path's random stream before the 240 monthly flat-price shocks.
- **Reuse:** anchoring is a pure offset, so the shifts don't depend on the growth inputs; the drift grid and strip reuse the main run's shifts.

<!-- generated:begin drift -->
| Driver | Input | Median CAGR before calibration | Median CAGR after (Precise) | Arithmetic mean of yearly returns |
|---|---|---|---|---|
| Equity (`equityRet − ter`) | 12.08% | 12.12% | 12.08% | 14.38% |
| House index | 7.30% | 7.25% | 7.30% | 7.61% |
| Rent | 7.00% | 6.99% | 7.00% | 7.04% |
| CPI (`costEsc`) | 5.00% | 4.99% | 5.00% | 5.05% |
<!-- generated:end drift -->

The page shows, for each driver, the median CAGR and the arithmetic mean of yearly returns, with the line *"Volatility makes the average year better than the typical long-run outcome."*

**Repo** changes are demeaned to zero. The path starts at the latest repo, so the loan rate is centred on the user's `loanRate`.

## 3. Path generator

Stationary block bootstrap (Politis–Romano), two pools, drawn independently. The common window for all series starts in 2009, so a single joint pool would drop 2008 from equity. A parametric t model loses skew and clustering, and a regime model can't be estimated from one cycle.

**Sampling.** Start at a uniform index. At each step, continue the block (next observation, circular) unless the next 32-bit draw falls below $\lfloor 2^{32}/b\rfloor$, which happens with probability ≈ 1/b.

**Mixed frequency.** Equity is simulated monthly. House, rent and CPI block changes are split evenly (in logs) across the block's three months. Repo moves monthly inside its block. The loan rate resets every third month on the repo at the end of the previous month, the EBLR rule.

**Pool S window** (owner's decision: 67 blocks):

<!-- generated:begin window -->
60 vs 67 quarters: P(renting wins) 78.6% vs **77.9%** (difference +0.7 pts, each ± 0.9%). Owner's rule: a user-facing limitation only if above 3 pts: **no**.
<!-- generated:end window -->

### 3a. Property persistence and block length

<!-- generated:begin vr-data -->
Data (de-smoothed, 67 quarters): **VR(4) 1.17, VR(8) 1.93, VR(16) 2.74**.
<!-- generated:end vr-data -->

House-only paths, α fixed at α̂, same overlapping-sum estimator. Path length 67 is bias-matched to the data; 80 is a 20-year path:

<!-- generated:begin vr -->
| Generator | Path length | VR(4) | VR(8) | VR(16) | RMSE vs data | Spread of 20-year cumulative log growth | Longest verbatim stretch | Share of history used | P(renting wins) |
|---|---|---|---|---|---|---|---|---|---|
| Block b = 1 (i.i.d.) | 67 | 0.95 | 0.88 | 0.73 | 1.32 | 0.255 | 2 q | 63% |  |
| Block b = 1 (i.i.d.) | 80 | 0.96 | 0.90 | 0.78 | 1.28 | 0.279 | 2 q | 70% |  |
| Block b = 4 | 67 | 0.92 | 1.03 | 0.95 | 1.17 | 0.315 | 12 q | 65% |  |
| Block b = 4 | 80 | 0.93 | 1.06 | 1.03 | 1.12 | 0.345 | 13 q | 72% |  |
| Block b = 8 | 67 | 0.92 | 1.16 | 1.21 | 1.00 | 0.368 | 21 q | 67% |  |
| Block b = 8 | 80 | 0.94 | 1.21 | 1.32 | 0.93 | 0.407 | 22 q | 74% | 77.5% ± 0.9% |
| **Block b = 12 (chosen)** | 67 | 0.93 | 1.24 | 1.38 | 0.89 | 0.377 | 27 q | 70% |  |
| **Block b = 12 (chosen)** | 80 | 0.95 | 1.29 | 1.52 | 0.80 | 0.414 | 29 q | 76% | 77.9% ± 0.9% |
| Block b = 16 | 67 | 0.94 | 1.29 | 1.52 | 0.81 | 0.372 | 32 q | 72% |  |
| Block b = 16 | 80 | 0.97 | 1.36 | 1.67 | 0.71 | 0.406 | 35 q | 79% | 78.0% ± 0.9% |
| Block b = 24 | 67 | 0.96 | 1.38 | 1.71 | 0.69 | 0.350 | 39 q | 76% |  |
| Block b = 24 | 80 | 0.99 | 1.44 | 1.88 | 0.58 | 0.381 | 43 q | 83% |  |
| AR-sieve, AIC (AR(1)) | 67 | 0.79 | 0.71 | 0.58 | 1.45 | 0.223 | — | — |  |
| AR-sieve, AIC (AR(1)) | 80 | 0.79 | 0.73 | 0.62 | 1.42 | 0.246 | — | — | 79.8% ± 0.9% |
| AR-sieve, AR(4) | 67 | 0.83 | 1.20 | 1.45 | 0.88 | 0.520 | — | — |  |
| AR-sieve, AR(4) | 80 | 0.86 | 1.28 | 1.65 | 0.76 | 0.572 | — | — | 77.2% ± 0.9% |
<!-- generated:end vr -->

<!-- generated:begin ar -->
AR-sieve fits (OLS on the demeaned de-smoothed series, no constant): AIC picks AR(1) with φ = -0.133; the forced AR(4) has φ = -0.344, 0.114, 0.397, 0.464.
<!-- generated:end ar -->

Reading the table:
1. **No stationary block length reproduces the data's VR(16).** The persistence is one boom-then-slowdown sequence, which any recombination breaks.
2. **The 20-year spread of house outcomes, which is what the decision depends on, barely changes between b = 8 and b = 16,** while the verbatim stretches grow. b = 12 (approved) sits between the two.
3. **The AR-sieve is a sensitivity only (owner's decision).**
   - AIC picks a low-order model with a negative lag-1 coefficient, which has *less* persistence than i.i.d. draws.
   - The forced AR(4) reaches VR(16) like the bootstrap's but produces a wider 20-year spread, because its persistence never ends where the observed cycle did.
   - P(renting wins) is reported in the last column for both.

**A 20-year path (80 blocks) is longer than the 67-block history.**
- **Every path reuses history.** See "share of history used".
- **Each path crosses the 2026 → 2009 seam about once inside a block** (expected ≈ 80(1 − 1/b)/67). That splices the latest slowdown onto the 2009 boom. Circular wrapping is kept because it makes every observation equally likely, which step 1 of §2 relies on.
- **No path can contain a longer property cycle than the one in 2009–2026.**

## 4. Property: de-smoothing and single-flat risk

$r_t = (1-\alpha)r^*_t + \alpha r_{t-1}$, so $r^*_t = (r_t - \alpha r_{t-1})/(1-\alpha)$, with $\hat\alpha$ = AC(1) of the observed quarterly changes. Each path draws α ~ N(α̂, SE²) clipped to [0, 0.6] and uses the de-smoothed series for the nearest grid value (step 0.02).

<!-- generated:begin geltner -->
| | Observed | Geltner α̂ |
|---|---|---|
| α̂ (SE) | — | 0.334 (0.121) |
| Quarterly vol, annualised | 4.4% | 6.2% |
| AC(1..4) | 0.33, 0.43, 0.50, 0.52 | -0.13, 0.22, 0.26, 0.35 |
| VR(4 / 8 / 16) | 2.17 / 3.85 / 5.95 | 1.17 / 1.93 / 2.74 |
| Falling quarters (worst) | 9 of 68 (-1.25%) | 16 of 67 (-3.50%) |
| Corr with equity (same blocks) | 0.10 | 0.11 |
<!-- generated:end geltner -->

**Single-flat risk** (owner's decision: 5%/yr default, slider 0–10%), labelled as an assumption:
$$\ln(1+g^{\text{flat}}_m) = \ln(1+g^{\text{index}}_m) + \frac{\sigma_{\text{flat}}}{\sqrt{12}}\,z_m.$$

**Where it enters the engine.** Only through the house growth path passed to `simulate(p, {paths: {house}})`. In `model_core.js` that path sets `houseV = p.price · H[m]` in `liquidate()`, so it changes the flat's market value at every year end and at sale, the selling brokerage, the property capital-gains tax, and therefore A's net worth.

It does not change the purchase price, stamp duty, loan, EMI, maintenance, property tax, repairs or insurance, and B is unaffected. Median calibration targets the index path before the shock, so the shock is median-zero.

<!-- generated:begin flat -->
| σ_flat | Log SD over 20 years | 90% range of your flat’s sale price ÷ index path | Mean ÷ median | P(renting wins) |
|---|---|---|---|---|
| 0% | 0.000 | 1.00 – 1.00 | 1.000 | 78.0% ± 0.9% |
| 5% (default) | 0.224 (simulated 0.220) | 0.69 – 1.44 | 1.025 | 77.9% ± 0.9% |
| 10% | 0.447 | 0.48 – 2.09 | 1.105 | 75.5% ± 1.0% |

Combined with index uncertainty (de-smoothed blocks and α draws), the total 20-year log SD of the flat's value at the default is **0.46**.
<!-- generated:end flat -->

## 5. Equity history length

Not extended. The 2000–2006 secondary series is a price index from personal GitHub repositories and is not ingested; pool E already contains 2008. This sensitivity would need that series ingested first, so it isn't reported.

## 6. Rent and CPI

Monthly log changes are deseasonalised by month-of-year means (estimated on 2011+ data; the factors sum to zero over a year), summed into the 3-month blocks, and bootstrapped jointly in pool S. There is no rent-from-CPI formula; the weak quarterly relationship in §1 doesn't support one. One CPI path drives running costs and the real-rupee deflator. Rent's persistence is partly a one-way slowdown, which the stationary bootstrap treats as cyclical, widening long-horizon rent dispersion.

## 7. Loan-rate paths

- **Repo:** $q_0$ = latest repo; each month $q_m = \mathcal R(q_{m-1} + \Delta q_m)$, reflecting at [3.5%, 9.5%], and kept on an exact $10^{-6}$ grid so equal levels compare equal.
- **Loan rate:** the user's `loanRate` until the first reset, then every third month the repo at the end of the previous month plus (`loanRate` − $q_0$).
- **Resets:** the engine's rules, unchanged. Extend the tenure up to the cap, or recompute the EMI; the EMI is forced up if it stops covering interest.

## 8. Parameter uncertainty

| Quantity | Treatment |
|---|---|
| Drift | the user's input, median-calibrated; its uncertainty shown through the drift grid and strip |
| Equity shape | empirical (bootstrap) |
| House α | drawn per path |
| Cross-pool correlation | 0 by default; sensitivity in §8a |
| Within-pool S dependence | empirical joint blocks |

### 8a. Equity–property dependence sensitivity

For target $\rho$: $w=\sqrt{|\rho|}$, $s=\operatorname{sign}\rho$, one standard normal $z_q$ per quarter, de-meaned residuals $e$:
$$e'^{E}_{m} = \sqrt{1-w^2}\,e^{E}_{m} + w\,\sigma_E\,\frac{z_{q(m)}}{\sqrt3},\qquad e'^{H}_{q} = \sqrt{1-w^2}\,e^{H}_{q} + s\,w\,\sigma_H\,z_q.$$
This preserves quarterly variances and induces a quarterly correlation of about $\rho$. The runs use common random numbers (same seed), so the differences are paired.

<!-- generated:begin rho -->
| ρ (equity, house) | Realised quarterly correlation | P(renting wins) | Change vs ρ = 0 |
|---|---|---|---|
| -0.3 | -0.291 | 76.1% ± 1.0% | -1.8 pts |
| **0 (default)** | -0.001 | 77.9% ± 0.9% | — |
| 0.3 | +0.286 | 79.7% ± 0.9% | +1.8 pts |

Largest move from the default: **1.8 pts**; the 3-pt rule says **not required**. Owner's decision: surfaced in the page limitations regardless.
<!-- generated:end rho -->

Positive dependence *raises* P(renting wins): the gap is less dispersed, so P moves away from 50% toward the side the median favours. Negative dependence is the cautious case, and independence is the middle one.

## 9. Outputs and base case

What the page shows:
- P(renting wins) with its Monte Carlo SE, updated live per chunk;
- the median gap;
- an equity × house drift grid (±2 pts) and a one-way strip (rent ±1 pt, loan spread ±0.5 pt), at Standard precision with the same seed;
- fan charts (P10–P90, P25–P75, median) for A and B;
- a histogram of the final gap;
- expected shortfall in both directions;
- a Spearman driver tornado with winner/loser medians;
- median CAGR and arithmetic mean per driver.

Every figure is shown nominal or real (each path deflated by its own CPI path).

Base case (calculator defaults):

<!-- generated:begin base -->
- **P(renting wins), Precise (10,000 paths): 78.0% ± 0.4%**; Standard (2,000): 77.9% ± 0.9%.
- Final gap B − A, nominal: P5 −₹3.16 Cr, P50 +₹3.33 Cr, P95 +₹21.50 Cr; the calculator's smooth gap is +₹3.26 Cr.
- Expected shortfall: in the worst 5% of paths for renting, the gap averages −₹4.82 Cr; in the worst 5% for buying, +₹33.13 Cr.
- Real (start-year rupees): P50 +₹1.27 Cr, P5 −₹1.10 Cr, P95 +₹8.25 Cr.
<!-- generated:end base -->

## 10. Performance and reproducibility

- **Counts:** fixed. Standard 2,000, Precise 10,000; never device-dependent. Target: Standard under about 1.5 s on desktop. Measured run times are reported at each phase checkpoint, not stored here, because they depend on the machine.
- **Worker flow:** a Web Worker computes the calibration shifts from the first 10,000 paths, then runs the engine in chunks of 500 and posts results after each chunk. Every path's random stream depends only on (seed, path index), so each partial result is an exact prefix of the final one.
- **Random numbers:**
  - xoshiro128** seeded per path from `SplitMix32(seed + i·0x9E3779B9)`;
  - block decisions and indices from 32-bit integers (rejection sampling avoids modulo bias);
  - normal draws by Acklam's inverse CDF, with the logarithm and square root built from basic arithmetic.
- **Guarantee, in tiers:**
  - **Every device:** the random draws are bit-identical.
  - **Same JavaScript engine family** (V8: Chrome, Edge, Android, Node; JavaScriptCore: Safari, iOS; SpiderMonkey: Firefox): results are bit-identical for the same seed and count.
  - **Across engine families:** results agree to about 1 part in 10¹³. `Math.pow`/`Math.exp` are "implementation-approximated" by the language standard, and the frozen calculator uses `Math.pow` (kept unchanged by the owner's decision). Displayed figures are identical unless a path's gap is within about ₹0.001 of zero.
- **Cross-engine checks:** in the Phase 7 browser smoke tests.

## 11. Data for the simulator

`pipeline/mc/estimate.py` writes the `mc` block of `web/data/market.json`, from the same rounded series the pages read:
- pool E;
- the observed quarterly house changes (de-smoothed in the browser for each α);
- pool S (rent, CPI, three monthly repo changes per block);
- α̂ and its SE;
- block lengths, the latest repo and its bounds;
- seasonal factors;
- both AR-sieve fits.

It is schema-validated.

## 12. Validation (all in `python -m pytest tests`)

1. **Zero volatility:** every path equals the calculator to ₹1, on seven input sets including a 0% loan rate and "on paper" mode (`tests/montecarlo.test.js`).
2. **Median calibration:** the median simulated CAGR equals the input for equity, house, rent and CPI exactly in Precise, and within sampling error in Standard; side runs reusing the main calibration match their own.
3. **Reproducibility:** same seed and count give identical results; another seed differs; Standard is an exact prefix of Precise.
4. **Historical replay:** the pools in their original order, without resampling, reproduce `backtest()` to ₹1 for windows starting in 2009, 2011 and 2013.
5. **Random numbers:** xoshiro128** matches its definition; normal quantiles and the arithmetic log and square root match reference values.
6. **Repo bounds:** respected.
7. **This document:** equals the output of `pipeline.mc.design_report` (`tests/test_design_doc.py`).
8. **Everything earlier:** calculator goldens, backtest checks, parity tests and data checks still pass.

## 13. Limitations shown to users

1. **"Your growth assumptions matter more than the randomness."** See the drift grid and strip.
2. **"Flat prices: one city-average index, about 17 years, one boom."** House risk comes mostly from modelling, not from observed history.
3. **"Recombining one history."** A 20-year path re-uses 2009–2026 and can't contain a longer property cycle than the one observed.
4. **"Probabilities are model probabilities."** Not forecasts; real-world tests number one or two independent 10-year windows.
5. **"Equity and flat prices are simulated as unrelated."** <!-- generated:begin limit-rho -->
If they tend to move together, renting's chance is about 2 pts higher; if they move oppositely, about 2 pts lower.
<!-- generated:end limit-rho -->
6. **"Your flat vs the city average is an assumption"** (§4).
7. **Not modelled:** liquidity and time to sell, forced sales, job loss, tax-law changes, rent control, HRA exemption, moving costs.
