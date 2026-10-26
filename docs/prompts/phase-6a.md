Phase 5 review — approved. Before Phase 6:
1. Commit .impeccable/config.json with its recorded reason (it's a project decision; this also clears git_dirty).
2. Strict mode: exclude only "proxy" and "fallback" months. Allow "approximation" (pre-Oct 2019 loan rates are a modelling rule, not missing data) and "smoothed". Show a note when the window includes approximated loan rates. Report the new strict-mode window counts.
3. Start the local server and open the backtest page in my browser so I can click through it manually.
4. Defer to Phase 7 (logged in CLAUDE.md): a shared stylesheet (approved for Phase 7, with before/after screenshot comparison of the calculator), the type-hierarchy finding (I'll decide then, for both pages together), and automated browser smoke tests.

Phase 6a: write docs/monte_carlo_design.md. NO CODE. Save this prompt to docs/prompts/phase-6a.md. I have a quant background — be rigorous, use equations where useful, and recommend one option per decision with reasons.

Data realities to design around (from market.json):
- Fund: 246 monthly returns, Apr 2006 – Sep 2026, including 2008. Optional secondary Nifty price series for 2000–2006.
- House: 68 quarterly changes, 2009–2026, smoothed (quarterly averages, likely appraisal/registration lag), roughly one property cycle.
- Rent and CPI: monthly from 2011 (2009–10 proxy/fallback), with seasonality.
- Repo: daily from 2001, discrete policy moves.
- Every backtest win rate rests on ~1 independent window. The Monte Carlo must not overstate certainty either.

Decisions the doc must cover:
1. Anchoring of means. Default: centre each asset's drift on the user's calculator assumptions (equity, house, rent growth, loan rate) and take only the SHAPE from history (volatility, correlation, fat tails, crash clustering). Offer a "history-anchored" alternative. Show exactly how drift is replaced (e.g. demean returns, then add the target drift in log space).
2. Path generation: stationary block bootstrap of JOINT return vectors vs a parametric model (multivariate Student-t, or a simple regime-switching model). Recommend one. Address mixed frequencies (monthly fund vs quarterly house): simulate on a quarterly grid and distribute within quarters, or another approach.
3. Property de-smoothing: Geltner (or similar) on the quarterly series. Estimate the smoothing parameter, show the de-smoothed volatility and its effect on the equity–property correlation. Plus the agreed single-property-risk setting (idiosyncratic volatility for one flat vs the index), labelled as an assumption.
4. Equity history length: whether to extend with 2000–2006 secondary data, and what that costs.
5. Rent and CPI: deseasonalise; model rent growth (and CPI for running costs) jointly with the other series or tie them to inflation.
6. Loan rate paths: how to simulate repo moves (e.g. bootstrap quarterly repo changes with bounds) and apply the decided reset rules.
7. Parameter uncertainty: with this little data, should vol and correlation be drawn from a distribution per path (or a shrinkage estimator used) rather than fixed point estimates?
8. Outputs: P(renting wins), percentiles of the final gap, expected shortfall of the gap, fan charts, and which inputs drive the losing paths. Nominal and real.
9. Performance and reproducibility: path count (default 5,000?), Web Worker, a named seeded random number generator, time budget on a mid-range phone.
10. Validation plan: zero-volatility test equals the calculator; simulated moments match targets; seed reproducibility; any other checks you'd want before trusting it.
11. Honest limitations to show users.

Wait for my review before writing any code. Commit and push the doc.
