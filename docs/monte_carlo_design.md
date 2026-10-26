# Monte Carlo page: design (Phase 6a)

Status: **proposal for owner review. No code until approved.**
All numbers below were computed from the committed panel (`data/processed/panel_monthly.csv` + `panel_flags.csv`, pipeline 0.4.0, data through Sep 2026). Notation: log returns $x_t = \ln(P_t/P_{t-1})$; "annual" means ×12 (monthly) or ×4 (quarterly) for means and ×√12 / ×√4 for volatilities unless stated.

## 0. Summary of recommendations

| # | Decision | Recommendation |
|---|---|---|
| 1 | Means | **Anchor every drift on the user's calculator inputs**; take only the shape from history. History-anchored mode as an option. Anchoring matches the **median** (geometric) path to the calculator. |
| 2 | Path generator | **Stationary block bootstrap, two pools**: equity monthly (2006–2026, keeps 2008); a joint quarterly "slow" pool (de-smoothed house, rent, CPI, Δrepo). Pools drawn independently. Quarterly grid for everything but equity. |
| 3 | Property | **Geltner de-smoothing, α̂ = 0.33** (σ: 4.4% → 6.2%/yr), α drawn per path from its sampling distribution. **Single-flat risk ON by default at 5%/yr**, labelled as an assumption. |
| 4 | Equity history | **Don't extend by default.** Use the 2000–2006 secondary series only as a sensitivity check. |
| 5 | Rent and CPI | **Deseasonalise monthly, then model jointly** in the quarterly slow pool. Don't tie rent to CPI by formula. |
| 6 | Loan rate | **Block-bootstrap quarterly repo changes** (inside the slow pool), demeaned, reflecting bounds 3.5%–9.5%; loan = repo + user spread; existing engine reset rules unchanged. |
| 7 | Parameter uncertainty | Drift: fixed at the user's view, with its uncertainty shown separately. Equity↔slow-pool correlation shrunk to 0. α drawn per path. No per-path vol/correlation draws otherwise. |
| 8 | Outputs | P(renting wins) **with its Monte Carlo error and a drift-sensitivity grid**; gap percentiles; expected shortfall both ways; fan charts; Spearman driver tornado + winner/loser driver medians. Nominal and real. |
| 9 | Performance | Web Worker; **adaptive path count** (1,000–5,000) to a 3-second budget; xoshiro128** with SplitMix32 seeding; seed shown and shareable. |
| 10 | Validation | Zero-volatility = calculator to ₹1; moment and anchoring checks; seed reproducibility; JS↔Python generator parity; historical replay = backtest. |

The single most important number for the user is not a volatility: it is that the drift (expected growth) of each asset is far less certain than its volatility. Equity's 20-year mean log return is 9.6% ± 4.6% a year (one standard error). The design keeps drift as the user's explicit assumption and never presents a Monte Carlo probability without showing how it moves with that assumption.

## 1. What the data can and cannot support

| Series | Sample used | n | Mean (ann.) | Vol (ann.) | Notes |
|---|---|---|---|---|---|
| Equity (fund NAV, log, monthly) | May 2006 – Sep 2026 | 245 | 9.6% | 20.7% | skew −0.94, excess kurtosis 5.5, worst month −30.7%, max drawdown −55% (Nov 2008). AC(1) of $x$ 0.02; AC(1) of $x^2$ 0.14; Ljung–Box Q(6) on $x^2$ = 14.5 > 12.6 (volatility clusters). 2008–09 = 36% of the total sum of squares. |
| House (BIS, log, quarterly, published points only) | Q2 2009 – Q1 2026 | 68 | 9.1% | 4.4% | AC(1..4) = 0.33, 0.43, 0.50, 0.52 (SE ≈ 0.12). Never fell over 4 quarters (worst +1.1%). Annual (Feb→Feb) changes: vol 6.8%. YoY peaked at 26% (Nov 2011). One cycle. |
| Rent (CPI housing/actual rents, log, monthly) | 2011 – Sep 2026 | 188 | 4.8% | 1.6% raw, 1.1% deseasonalised | Month-of-year dummies explain 48% of monthly variance. YoY growth AC(12) = 0.77: very persistent, and partly a secular slowdown (≈9% in 2012 → ≈2% in 2026). |
| CPI urban (log, monthly) | 2011 – Sep 2026 | 188 | 5.2% | 2.1% raw, 1.5% deseasonalised | Month dummies explain 46%. YoY corr with rent 0.66; quarterly regression of rent on CPI: slope 0.13, R² 0.05. |
| Repo (quarter-end) | Q2 2001 – Q3 2026 | 101 changes | — | 0.88 pts/yr | 50% of quarters unchanged; moves on a 25 bp grid (largest −250 bp, Q1 2009); AC(1) of changes 0.43 (easing/tightening cycles); level 4.0%–9.0%. |

Cross-correlations on common quarters (2009Q3–2026Q1, n = 67; SE of a correlation near zero ≈ 0.12):

| | equity (quarter-end) | house (observed) | house (de-smoothed) | Δrepo |
|---|---|---|---|---|
| equity | 1 | 0.11 | 0.13 | 0.04 |
| house (de-smoothed) | 0.13 | 0.94 | 1 | 0.22 |

Implications:
- **Equity shape is well identified** (vol SE ≈ 0.9 pts); **equity mean is not** (SE 4.6 pts).
- **House shape is weakly identified**: 17 years, one cycle, a heavily smoothed index, never a nominal annual fall. Anything the model says about house *risk* is mostly assumption, and must be labelled so.
- **No cross-correlation with equity is distinguishable from zero.** Only house↔repo (0.22) is borderline.
- **Effective independent history for a 10-year question: about 1–2 windows** (17 years of house data). The Monte Carlo cannot manufacture independent history; it can only recombine the one we have under explicit assumptions.

## 2. Decision 1: anchoring of means

**Recommendation: anchor on the user's inputs (default); "history-anchored" as an option.**

For each driver $k$ with historical log changes $x_{k,t}$ on its native period (month for equity, quarter for the slow pool), sample mean $\bar x_k$, and the user's annual rate $R_k$:

$$\tilde x_{k,t} = x_{k,t} - \bar x_k + m_k,\qquad m_k = \frac{\ln(1+R_k)}{h},\quad h = 12 \text{ (monthly) or } 4 \text{ (quarterly)}.$$

Targets: equity $R = $ `equityRet − ter` (the calculator compounds exactly this), house $R = $ `appreciation`, rent $R = $ `rentEsc`, CPI $R = $ `costEsc`. Repo changes are demeaned to **zero** (no drift) and the path starts at the latest repo, so the loan rate is centred on the user's `loanRate` = latest repo + spread.

Why log-space and median matching. The stationary bootstrap draws each observation with probability $1/T$ (circular wrap), so $\mathbb E\big[\sum_{t=1}^{N}\tilde x_t\big] = N m_k$ exactly. Hence $\mathbb E[\ln W_N/W_0] = \ln(1+R_k)\cdot N/h$: the **median** path compounds at the user's rate, and the **mean** sits above it by roughly $e^{\sigma^2 T/2}$ (volatility drag reversed). This is the only choice under which "zero volatility" reproduces the calculator exactly, and it matches how users read "12.4% a year" (a CAGR). The page will say plainly: *"Half the simulated paths do better than your assumption, half worse; the average path does better than the typical one."*

History-anchored mode: $m_k = \bar x_k$ (equity 9.6%, house 8.8% de-smoothed, rent 4.8%, CPI 5.2%; repo still demeaned to zero, since a 25-year fall from 9% to 5% must not be extrapolated). Shown with the standard errors from §1, and with a warning that house growth was measured over a single boom-then-slowdown cycle.

## 3. Decision 2: path generation

**Recommendation: two-pool stationary block bootstrap** (Politis–Romano), not a parametric model.

| | Joint block bootstrap, one pool | Multivariate Student-t | Regime switching (2 states) | **Two-pool block bootstrap** |
|---|---|---|---|---|
| Fat tails, skew | yes (empirical) | symmetric tails only | partly | **yes** |
| Crash clustering (2008) | yes | no (iid) | yes, if regimes fit | **yes (within blocks)** |
| Keeps 2008 for equity | **no**: common window starts 2009Q3 | yes | yes | **yes** |
| House persistence (AC to lag 4) | yes | no | partly | **yes** |
| Parameters to estimate | block length | ν, Σ (15 terms) | ~20, from one cycle | 2 block lengths |
| Scenarios outside history | no | yes | yes | no (mitigated by de-smoothing and single-flat risk) |

The decisive fact: the only window where all series exist starts in 2009Q3, which **drops the 2008 crash**, the event behind 36% of equity's historical variance. A joint pool would therefore understate equity tails badly. A parametric t fits a symmetric tail to a negatively skewed series and loses clustering. A regime model cannot be estimated from one cycle. Splitting the pools costs only cross-pool correlation, which the data cannot distinguish from zero (§1), and setting it to zero is a deliberate shrinkage (§8).

**Pool E (equity, monthly):** $\{\tilde x^{E}_t\}$, May 2006 – latest, $T = 245$. Expected block length $b_E = 6$ months. Volatility clustering has an AC(1) of 0.14 on $x^2$ and a crash sequence of about 3–5 months, so 6 keeps whole crash episodes together without collapsing to a few long blocks. Politis–White automatic selection on $x^2$ gives a similar order; to be confirmed in Phase 6b.

**Pool S (slow, quarterly):** joint vectors $s_t = (\tilde h^*_t,\ \tilde r_t,\ \tilde c_t,\ \Delta q_t)$: de-smoothed house, deseasonalised rent, deseasonalised CPI, repo change. Expected block length $b_S = 8$ quarters, because house autocorrelation stays near 0.5 out to lag 4, rent YoY AC(12) is 0.77, and repo AC(1) is 0.43. Longer blocks keep cycles intact. With $T \approx 67$ there are only about 8 blocks per sample: the bootstrap will recycle the one cycle we have, and the page says so.

Sampling (both pools, circular): start index $U\{1..T\}$; at each step continue the block with probability $1-1/b$, else jump to a new uniform start.

**Mixed frequencies.** Simulate equity monthly and everything else on a quarterly grid; feed the engine monthly arrays:
- house: $g^{H}_m = e^{\tilde h^*_q/3}-1$ for each month of quarter $q$ (geometric split; the engine only uses house value at year ends and sale);
- rent, CPI: same geometric split (the engine steps rent and costs once a year, so the within-quarter shape is irrelevant);
- loan rate: constant within each quarter (matches the EBLR quarterly reset rule already in the engine);
- equity: native monthly.

No interpolation enters the volatility estimates: house statistics come from published quarterly values only (decided in Phase 4).

**Sample window for pool S.** Rent/CPI are proxy/fallback in 2009Q3–2010Q4 (7 of 67 quarters). Dropping them leaves 60 quarters but also drops the 2009–11 house boom, the only boom in the data. **Recommendation: keep them for shape** (drift is replaced anyway), and test sensitivity with the 60-quarter window. This conflicts with the Phase 4 rule "Monte Carlo stats use only real and smoothed values". **Owner to decide.**

## 4. Decision 3: property de-smoothing and single-flat risk

The BIS series is an average of transactions within each quarter (averaging alone induces AC(1) ≈ 0.25 in a random walk; Working, 1960), plus registration/valuation lags. First-order Geltner model:

$$r_t = (1-\alpha)\, r^*_t + \alpha\, r_{t-1}\quad\Rightarrow\quad r^*_t = \frac{r_t - \alpha\, r_{t-1}}{1-\alpha},\qquad \hat\alpha = \widehat{\mathrm{AC}}(1) = 0.334\ (\mathrm{SE}\approx 0.12).$$

| | Observed | Averaging only (α = 0.24) | **Geltner α̂ = 0.33** |
|---|---|---|---|
| Quarterly vol, annualised | 4.4% | 5.5% | **6.2%** |
| AC(1..4) of returns | 0.33, 0.43, 0.50, 0.52 | — | −0.13, 0.22, 0.26, 0.35 |
| Variance ratio, 4 / 8 / 16 quarters | 2.17 / 3.86 / 5.97 | — | 1.17 / 1.94 / 2.75 |
| Quarters with a fall | 9 of 68 (worst −1.25%) | — | 16 of 67 (worst −3.5%) |
| Corr with equity (quarter-end) | 0.11 | — | 0.13 |

Reading this:
- **De-smoothing raises short-horizon volatility by about 40%** and deepens falling quarters (9 → 16, worst −1.25% → −3.5%), but **leaves positive autocorrelation at lags 2–4**. That's the property cycle, not smoothing. Higher-order filters (Okunev–White; Fisher–Geltner–Webb) would remove it too, but with 68 observations they would be fitting noise, and removing the cycle would *understate* long-horizon risk.
- **The block bootstrap (b = 8 quarters) preserves the remaining persistence.** That's the reason to prefer it over i.i.d. draws: the de-smoothed 16-quarter variance ratio is 2.75, so treating quarters as independent would understate 4-year house volatility by about 40% ($\sqrt{2.75}\approx1.66$ in standard deviation).
- **De-smoothing barely moves the equity–house correlation** (0.11 → 0.13, both inside one SE of zero). It doesn't change the independence decision.
- **α uncertainty is propagated.** Each path draws $\alpha \sim \mathcal N(0.33, 0.12^2)$ truncated to $[0, 0.6]$ and de-smooths with it, so the house vol a path experiences ranges over roughly 4.6%–8%. This is the largest structural uncertainty in A's risk; drawing it is cheap (precompute $r^*$ for a grid of α values).

**Single-flat risk (assumption, labelled).** One flat ≠ the big-city index. Multiplicative idiosyncratic random walk on top of the index path:

$$V_t = P\cdot I_t \cdot e^{\varepsilon_t},\qquad \varepsilon_t = \varepsilon_{t-1} + \sigma_{\text{flat}}\sqrt{\Delta t}\,z_t,\quad z_t \sim \mathcal N(0,1),$$

with zero drift in $\varepsilon$, which is **median-preserving**, consistent with §2. At $\sigma_{\text{flat}} = 5\%$/yr, the flat's value after 10 years has a ±16% (1 SD) spread around the index, and its mean is about 1.3% above its median. **Default 5%, slider 0–10%.** There is no Indian estimate available to us; repeat-sales studies abroad find individual-home dispersion around city indices of a similar or larger order, partly measurement noise. The page labels it *"Your flat vs the city average: an assumption, not data"* and shows P(renting wins) at 0% and 10%.

## 5. Decision 4: equity history length

The secondary Nifty price series (Jun 2000 – 2006, stitched from three personal GitHub repositories, not ingested) would add the 2000–03 bear market and the 2003–07 bull run.

| | Benefit | Cost |
|---|---|---|
| Extend pool E to 2000 | one more bear market; T 245 → ~315 | price index, not total return (needs an assumed dividend yield ≈ 1.3–1.5% and TER); secondary provenance against our "real data only" rule; a regime (pre-2008, no index funds) with different microstructure |

**Recommendation: don't extend by default.** Pool E already contains 2008, a deeper crash (−55% drawdown) than 2000–03, and drift is replaced anyway, so the extension only changes shape. Phase 6b reports, as a validation item, how P(renting wins) moves when pool E is extended. If it moves by more than its Monte Carlo error, that goes into the limitations text.

## 6. Decision 5: rent and CPI

**Deseasonalise at the monthly level, then aggregate.** For series $k \in \{\text{rent}, \text{CPI}\}$, with month-of-year means $\mu_{k,j}$ estimated on 2011+ (real) data:

$$d_{k,t} = x_{k,t} - \big(\mu_{k,j(t)} - \bar\mu_k\big),$$

which removes about 47% of monthly variance and preserves the annual total (seasonal terms sum to zero over a year). Quarterly growth = sum of the three $d_{k,t}$. Because the engine steps rent and costs annually, seasonality would otherwise only add noise.

**Model rent and CPI jointly inside pool S; don't tie rent to CPI by formula.** A formula such as rent = CPI + spread + noise imposes a structure the quarterly data reject (slope 0.13, R² 0.05), while YoY comovement (0.66) and rent's own persistence (AC(12) = 0.77) are captured automatically by joint blocks. One CPI path drives running costs and the real-rupee deflator, anchored on `costEsc`. The calculator has no separate inflation input, and `costEsc` (5%) is close to measured CPI (5.2%).

Caveat (stated on the page): rent growth's persistence is partly a one-way slowdown, 9% → 2%. A stationary bootstrap treats it as cyclical, which **widens** long-horizon rent dispersion somewhat. This errs toward less certainty, which is the safe side.

## 7. Decision 6: loan-rate paths

Repo changes $\Delta q_t$ live in pool S (so the house↔repo comovement of 0.22 and the rate-cycle persistence come along), demeaned to zero. Path: $q_0 =$ latest repo (5.50%, 7 Oct 2026); $q_t = \mathcal R(q_{t-1} + \Delta q_t)$ with $\mathcal R$ reflecting at **[3.5%, 9.5%]**: the 2001–2026 range (4.0%–9.0%) widened by 0.5 pts, an assumption. Bootstrapped moves stay on the 25 bp grid. Loan rate in quarter $t$ = $q_{t-1}$ + spread, with spread = user `loanRate` − $q_0$ (2.5 pts by default). This is the EBLR rule already in the engine and the backtest. Reset response (extend tenure up to the cap, or recompute EMI; EMI forced up if it stops covering interest) is the existing `simulate()` behaviour, unchanged.

## 8. Decision 7: parameter uncertainty

| Quantity | Uncertainty | Treatment | Why |
|---|---|---|---|
| Drift (all) | large (equity SE 4.6 pts) | **fixed at the user's input**; uncertainty shown via the drift-sensitivity grid (§9) | Drawing drift per path would blend "market risk" with "I don't know the mean" into one number the user can't act on. Kept separate and visible. |
| Equity vol, tails, clustering | small (vol SE 0.9 pts) | empirical (bootstrap) | Well identified. Resampling already varies realised vol path to path. |
| House de-smoothing α | large (SE 0.12) | **drawn per path** (§4) | Biggest structural driver of A's risk; cheap to propagate. |
| Cross-pool correlations | SE 0.12, estimates ≈ 0.1 | **shrunk to 0** (independent pools) | Not distinguishable from zero. Shrinkage toward zero is the minimum-variance estimate here, and zero correlation between equity and house *maximises* the dispersion of the gap B − A: errs toward less certainty. Sensitivity: ρ = +0.3 via a common quarterly factor, reported in validation. |
| Within-pool S dependence | moderate | empirical joint blocks | Keeps house↔repo and rent↔CPI comovement without estimating a covariance matrix. |

No shrinkage estimator for covariance matrices is needed, because no covariance matrix is estimated: that's a side benefit of bootstrapping.

## 9. Decision 8: outputs

For each path $i$: final gap $G_i = B_i - A_i$ (after sale and tax, or on paper, matching the calculator toggle), nominal and real (deflated by that path's CPI).

1. **P(renting wins)** $= \frac1n\sum \mathbf 1[G_i>0]$, shown with its Monte Carlo error $\sqrt{\hat p(1-\hat p)/n}$ (≤ 0.7 pts at n = 5,000), and always next to a **3×3 drift grid**: equity drift ±2 pts × house drift ±2 pts. This puts the dominant, unmodelled uncertainty on screen. Probabilities above 95% or below 5% get the line *"under these assumptions; history has only one or two independent 10-year windows to test them on."*
2. **Gap percentiles**: P5, P25, P50, P75, P95, plus A's and B's own P5/P50/P95.
3. **Expected shortfall, both directions**: $\mathrm{ES}^{B}_{5\%} = \mathbb E[G \mid G \le q_{5\%}(G)]$ (how badly renting can lose) and $\mathrm{ES}^{A}_{5\%}$ on $-G$ (how badly buying can lose).
4. **Fan charts**: yearly P10–P90 and P25–P75 bands for A, B and the gap, with the calculator's smooth path overlaid (it should track the median).
5. **What drives the losing paths**: per path, record realised annualised equity return, house return (including single-flat risk), rent growth, average loan rate, and the timing of equity's worst 12 months. Show (a) a **Spearman rank-correlation tornado** of each driver with $G$, and (b) **median of each driver in "renting lost" vs "renting won" paths**. Rank correlation is robust to the fat tails; no regression model to explain.
6. Optional histogram of $G$ with a zero line, matching the backtest page's chart.

## 10. Decision 9: performance and reproducibility

Measured: the existing engine runs a 20-year path in ~0.43 ms on desktop Node (5,000 paths ≈ 2.1 s, engine only). A mid-range phone is typically 3–4× slower, so ~6–9 s.

- **Web Worker** runs the simulation; the page stays responsive and shows progress.
- **Adaptive path count**: run a first batch of 250, time it, and choose $n$ so the total stays within **3 s**, clamped to **[1,000, 5,000]**. Results render progressively after each batch of 500. The chosen $n$ and the Monte Carlo error are shown. (At n = 1,000 the error on P(win) is at most 1.6 pts.)
- **Engine**: reuse `simulate()` with paths. That's the single engine and parity is already tested. If profiling in 6b shows the per-path cost can be halved without changing outputs (e.g. skipping unused yearly records), that change goes behind an option and keeps the golden tests bit-identical.
- **RNG: xoshiro128\*\*** (period $2^{128}-1$, 32-bit integer operations via `Math.imul`, passes BigCrush), seeded by **SplitMix32** from a 32-bit seed. Normal draws via Box–Muller (only single-flat risk and the α draw need normals). Python gets an identical port used only in tests, giving bit-identical streams.
- **Reproducibility contract**: same seed + same inputs + same `market.json` (its `git_commit`) → identical results. The seed defaults to a fixed value (e.g. 20261026), is shown on the page with a "new seed" button, and is included in a shareable URL.
- **Data**: the pipeline publishes an `mc` block in `market.json`: pool E (245 demeaned log returns), pool S (67 × 4 demeaned quarterly vectors, plus the raw house series so α can be redrawn), seasonal factors, α̂ and its SE, latest repo, and repo bounds. Estimation stays in Python, simulation in JS. Size ≈ 10 KB.

## 11. Decision 10: validation plan (all automated, in `python -m pytest tests`)

1. **Zero-volatility limit**: with all residuals set to zero and σ_flat = 0, every path equals the calculator to ₹1, on the 14 parity cases.
2. **Anchoring**: over 100,000 paths, the mean of simulated annualised log returns equals each target within 3 Monte Carlo SEs; the median terminal fund and house values are within 1% of the calculator's.
3. **Shape**: simulated monthly equity vol, skew, kurtosis and AC(1) of $x^2$, de-smoothed house vol, house VR(4) and VR(8), the rent/CPI correlation and the repo change distribution are each within tolerance of the pool statistics. Tolerances are set from the bootstrap's own sampling error.
4. **Seed reproducibility**: same seed → bit-identical outputs in JS, run twice and in a Worker vs the main thread. **JS↔Python generator parity**: identical index streams for a fixed seed.
5. **Historical replay**: a "path" equal to the actual history (no resampling, history-anchored) reproduces `backtest()` for the same start month to ₹1.
6. **Invariants**: repo within bounds; loan balance never rises; loan ends by the tenure cap; no NaN; nominal ≥ 0 fund values.
7. **Convergence**: P(win) at 5,000 vs 50,000 paths differs by less than 2 Monte Carlo SEs.
8. **Sensitivity report** (written to the quality report, not a pass/fail): 60- vs 67-quarter pool S; pool E extended to 2000; cross-pool ρ = 0.3; b_E ∈ {3, 6, 12}, b_S ∈ {4, 8, 12}; σ_flat ∈ {0, 5, 10}%. Any setting that moves P(win) by more than 5 pts is listed in the page's limitations.
9. **Calibration sanity (history-anchored)**: the realised gaps of the actual historical 5-year windows should fall inside the simulated 90% band about 90% of the time. With 3 independent windows this is a smoke test, not a proof, and is labelled that way.

## 12. Decision 11: honest limitations to show users

Shown in plain language on the page:
1. **"Your growth assumptions matter more than the randomness."** The simulation varies the *path*, not your long-run expectations. See the drift grid.
2. **"Flat prices: one city-average index, 17 years, one boom."** House risk comes mostly from our modelling (de-smoothing, your-flat-vs-average), not from observed history. The index never fell over a full year in this period.
3. **"Recombining one history."** Paths are stitched from blocks of 2006–2026 (equity) and 2009–2026 (everything else). Events unlike anything in that period (a long property slump, a decade of high rates) are under-represented.
4. **"Probabilities are model probabilities."** A 90% chance here means 90% of simulated paths under these assumptions, not a forecast. Our real-world record of 10-year tests is one or two windows.
5. **Not modelled**: liquidity and time to sell, transaction-cost shocks, job loss or forced sale, tax-law changes, rent control, HRA exemption, moving costs, behaviour (panic-selling the fund in a crash).
6. **Equity and house are drawn independently**, because the data can't detect a link. If you believe they move together, renting's result becomes less spread out.

## 13. Open questions for the owner

1. Pool S window: 67 quarters including the 7 proxy/fallback quarters (recommended, keeps the 2009–11 boom) or 60 real quarters (consistent with the Phase 4 stats rule)?
2. Single-flat risk default: 5%/yr (recommended) or 0% with the slider?
3. Repo bounds [3.5%, 9.5%]: acceptable as an assumption?
4. Should the drift grid also include rent growth ±1 pt (a third axis as small multiples), given rent is the calculator input furthest from history (7% vs 4.9%)?

## Appendix: reproducing the numbers

Computed from `data/processed/panel_monthly.csv` and `panel_flags.csv` (pipeline 0.4.0): log changes; house uses published mid-quarter months only; rent/CPI use real and smoothed months (2011+); deseasonalising by month-of-year mean of monthly log changes; variance ratio $\mathrm{VR}(k) = \mathrm{Var}(\sum_{j<k}x_{t-j}) / (k\,\mathrm{Var}(x_t))$ with overlapping sums (biased low in small samples; equity VR at 36–60 months, 0.2, is dominated by the 2008 crash and rebound and is not used). Phase 6b will turn these calculations into pipeline code that publishes the `mc` block and asserts these values in tests.
