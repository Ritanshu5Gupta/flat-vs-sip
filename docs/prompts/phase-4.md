Phase 3 review — approved, with these changes:

1. June 2013 CPI join: accepted. Record it in the Decisions log. Treat the 2013 gap vs BIS-implied CPI as a BIS-deflator difference. Do NOT adjust our chained CPI toward it. Keep the warning in the quality report, annotated.
2. HRA smoothing: switch to the alternative. Remove the excess growth in Jul–Oct 2017 by replacing those months' growth with the median growth of the surrounding 12 months (excluding flagged months). Leave all other months untouched. Keep the raw series. Report the new long-run rent CAGR.
3. Check July 2021 and January 2024 explicitly for smaller HRA steps (7th CPC HRA revisions when DA crossed 25% and 50%). Show me the rent growth around both dates. Smooth only if a step is clearly visible, using the same method.
4. Coverage before 2011: for Jan 2009–Dec 2010, use BIS-implied CPI as the inflation fallback (labelled "fallback") and general CPI growth as a rent-growth proxy (labelled "proxy"). Record per-month quality flags (real / interpolated / approximation / proxy / fallback / smoothed) for every series in the panel.
5. Confirm matplotlib is pinned in requirements.txt and sim.py is still present.

Then Phase 4. Save to docs/prompts/phase-4.md.

Phase 4: publish the data the web pages read, and lock the maths down.
- Write web/data/market.json, generated only from the validated panel. Schema:
  - meta: generated_at, pipeline version, git commit, and per series: source, units, frequency, first and last date, and the per-month quality flags (compact run-length form is fine).
  - series: compact arrays keyed by month (YYYY-MM).
  - stats: annualised mean, volatility and pairwise correlations of returns for later Monte Carlo use. Compute house-price stats on QUARTERLY changes, not interpolated monthly ones, and say so in meta.
- Add a JSON Schema file and validate market.json against it in tests.
- Keep market.json under 300 KB. Report the actual size.
- Parity test: run web/model_core.js (via Node) and pipeline/sim.py on at least 10 input combinations, including the base case, old regime + 80C, 5/12/30-year horizons, and tenure longer than horizon. Final A and B must match to ₹1. Golden base case after sale and tax: A 36,749,656 and B 69,395,179.

Acceptance criteria: one test command runs the data checks, schema check, parity tests and calculator goldens, all green, pushed.

Checkpoint: the market.json size, a short excerpt of its meta block, the quality-flag counts per series, and the parity test output. Explain JSON, schemas and golden tests in plain terms.
