Phase 2 review — approved, with two fixes before Phase 3:
1. Truncation guard: every extractor must check row counts against the expected months for the requested date range and fail loudly if short. MoSPI matters most: if it ever enforces its 10-record limit, we must fail, not silently continue. Add a test that feeds a 10-row MoSPI response and expects failure.
2. Document the MoSPI legacy-TLS exception in CLAUDE.md (why, scope = MoSPI only, remove when their server is fixed). Confirm the CRLF-to-LF fix is committed and pushed, and the working tree is clean.

Decisions (add to the Decisions log):
- Loan rate = repo + spread. Default spread = calculator loan rate minus the latest repo (8.0% − 5.5% = 2.5%), configurable. Reset quarterly (EBLR practice). Months before Oct 2019 are labelled "approximation" in metadata.
- Rent growth = CPI housing pieces chained on month-on-month growth: Back (2011–12) → Current base 2012 (2013 onward) → base 2024 "actual rents" (from its start), linked at overlap months. Smooth the pay-commission HRA step(s); keep raw and smoothed.

Phase 3: turn raw downloads into one clean monthly panel. Code in pipeline/transform/. Save this prompt to docs/prompts/phase-3.md.

Build these month-end series:
- fund: regular plan (100822) before Jan 2013, chain-linked to the direct plan (120716) from Jan 2013, splice labelled in metadata. Keep fund_reg as an alternative. liquid: HDFC Liquid (100868). Detect and splice face-value changes (one-day ratio above 5× or below 0.2×), logging date and factor. The known case is HDFC Liquid, ×100 on 30 Aug 2015.
- house_idx (nominal) and real house index: FRED quarterly values are period averages. Assign each to its mid-quarter month and log-interpolate to monthly. Document this in code comments.
- cpi: MoSPI CPI urban general, chained across bases on growth rates. Cross-check against the implied CPI (QINN628BIS / QINR628BIS × 100). Flag divergence above 1.5 percentage points a year.
- rent_idx: chained as decided. Detect step jumps (month-on-month change above 3× the rolling median absolute change), smooth the HRA step(s), keep raw and smoothed. I want before/after charts.
- repo and loan_rate: month-end repo from the daily BIS series. loan_rate as decided.

Validation suite (pytest, tests/test_data_quality.py). The pipeline fails if any check fails:
- No gaps inside each series' coverage window.
- No month-on-month move beyond a per-series bound: fund ±35%, liquid 0–2%, house index ±6%, CPI ±3%, repo ±1.5 pts.
- Fund vs fund_reg monthly return correlation above 0.99.
- Latest data point no more than N months old, with N set per series (FRED lags ~2 quarters; allow for that).
- Every run writes a human-readable data/quality_report.md.

Acceptance criteria: one command produces data/processed/panel_monthly.csv and quality_report.md, all checks green, tests pass, pushed.

Checkpoint: show me the quality report, the rent before/after charts, a chart of loan_rate vs repo, and the chained-CPI vs implied-CPI comparison. Explain what chain-linking is, in plain terms.
