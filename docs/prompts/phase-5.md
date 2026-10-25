Phase 4 review — approved. Small items:
1. Optional: if a tiny free package fully validates the timestamp format, add and pin it. Otherwise leave it.
2. Add to "Open questions" in CLAUDE.md: measured rent growth 2011–2026 is 4.88% a year vs the calculator's 7% default, and house growth is ~9.1% vs 7.3%. The calculator stays frozen; this is for a later decision by me.

Phase 5: the Backtest page. Save to docs/prompts/phase-5.md.

ENGINE (all changes behind optional parameters; with no paths passed, behaviour must be byte-for-byte identical):
- Extend web/model_core.js so simulate() accepts optional monthly paths: house growth, fund growth, rent growth, CPI (for scaling running costs), and loan rate.
- Loan rate per the Decisions log: rate resets quarterly. Default response to a reset = tenure extension, capped at a configurable maximum (default 30 years from start). EMI is forced up whenever the current EMI no longer covers interest (no negative amortisation). Alternative setting: recompute EMI with fixed tenure.
- Extend pipeline/sim.py identically. Add parity tests WITH paths: at least 5 real historical windows from market.json, matching to ₹1.
- Add backtest(params, market, startMonth, horizon, options) and backtestAll(params, market, horizon, options).
- Entry-scaling option (setting name: entryMode):
  - "same flat" (DEFAULT): price at start = user price × house_idx(start)/house_idx(latest); rent at start = user rent × rent_idx(start)/rent_idx(latest); running costs and one-time costs scaled by CPI the same way.
  - "same deal": user's price and rent used as-is at the start date (this reproduces my prototype).
- Results in nominal and real (start-month rupees, deflated by chained CPI).
- Strict mode: only allow start dates where every series used is "real" or "interpolated" for the whole window (no proxy/fallback/approximation). Default off, with a visible toggle.

PAGE (web/backtest.html; match the calculator's visual design exactly — fonts, colours, spacing, components; add a simple link between the two pages for now):
- Inputs: start month, horizon, nominal/real toggle, entry mode, strict mode, loan spread, loan reset behaviour, plus the calculator's assumptions, with growth rates replaced by "historical".
- Headline: A vs B for the chosen start; win rate across all valid starts, always shown with the number of independent (non-overlapping) windows it rests on.
- Charts: net-worth paths for the chosen start; distribution of the final gap across all starts; final outcome by start date (entry-timing chart); a small sensitivity strip for loan spread ±0.5 pts.
- Data coverage banner from market.json quality flags: which months in this window are real, interpolated, approximation, proxy or fallback.
- Methodology section: sources with dates from market.json meta, the entry-mode explanation, known limitations, in plain language.

ACCEPTANCE:
- Calculator goldens and all existing tests still pass; calculator page unchanged.
- In entry mode "same deal", with rent growth fixed at 7% and loan rate fixed at 8%, the backtest reproduces my prototype: renting ahead in 25/25 15-year windows and 61/85 10-year windows. Then report the same counts in "same flat" mode with historical rent and loan rates, and explain the difference.
- Works at 390 px width, light and dark mode, keyboard navigation, no console errors.
- Pushed.

Checkpoint: desktop and mobile screenshots, the reproduction check, the "same flat" vs "same deal" comparison, and the parity-with-paths output. Explain why the page must be opened through a local web server (not by double-clicking the file) to load market.json.
