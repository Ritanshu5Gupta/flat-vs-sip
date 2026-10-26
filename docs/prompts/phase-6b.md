Design revision 2 approved, including b = 12, the median calibration step, the tiered reproducibility guarantee, and surfacing the correlation sensitivity in limitations. Keep Math.pow in the frozen engine unchanged.

One addition: add an AR-sieve bootstrap (fit a low-order AR to de-smoothed house growth, bootstrap residuals) as a SENSITIVITY ONLY, reported in the doc next to b = 12: VR(4/8/16) and P(renting wins). Not a user-facing mode.

Phase 6b: implement the approved design. Save to docs/prompts/phase-6b.md.

PIPELINE
- Generate the bootstrap pools in committed code: pool E (monthly equity residuals) and pool S (quarterly de-smoothed house, deseasonalised rent and CPI, Δrepo), with α̂ and its SE. Add them to web/data/market.json (keep the file under 300 KB; report size). Schema-validated.
- Regenerate every figure in docs/monte_carlo_design.md from committed code: VR table, 60-vs-67 difference, correlation sensitivity, AR-sieve sensitivity, single-flat dispersion. Replace "provisional" figures and add a test that fails if the doc and the code disagree.

ENGINE (web/montecarlo.js + Web Worker; reuse simulate() with paths)
- Exactly as designed: two-pool stationary block bootstrap, median calibration, Geltner α per path, 5% single-flat shock, repo reflecting bounds, xoshiro128** per path from SplitMix32, integer block decisions, arithmetic-only normal draws.
- Fixed path counts: Standard 2,000 / Precise 10,000, chunks of 500, live refinement, SE of P shown.

PAGE (web/montecarlo.html, matching the calculator and backtest design; link all three pages)
- Headline: P(renting wins) ± SE, and median gap.
- Equity × house drift grid, and the one-way strip (rent ±1 pt, loan spread ±0.5 pt).
- Fan charts for A and B net worth, distribution of the final gap, expected shortfall both ways, driver tornado. Nominal and real.
- Controls: quality setting, seed with a "new seed" button, single-flat risk slider, shareable URL (inputs + seed + quality).
- Limitations panel in plain language: history reuse and the 17-year cycle limit, equity mean uncertainty, the correlation sensitivity, and the single-flat risk assumption.

TESTS
- Zero volatility (all shocks off) = calculator result exactly.
- Median simulated CAGR = input for every anchored driver (within tolerance).
- Same seed + count = identical results in Node. Standard = exact prefix of Precise.
- Historical-replay mode (pools in original order, no resampling) reproduces the backtest for a matching window.
- Doc figures match code output.
- Calculator goldens, backtest parity and all existing tests still pass.

ACCEPTANCE: all tests green; Standard run under ~1.5 s on desktop (report the measured time); 390 px, light/dark, keyboard, no console errors; pushed.

Checkpoint: screenshots (desktop + mobile), the final (non-provisional) P(renting wins) ± SE for the base case, the regenerated VR and correlation tables, the AR-sieve result, measured run times, and the test summary.
