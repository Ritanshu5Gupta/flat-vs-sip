# Flat vs SIP — project brief

Compares two people with identical cash: A buys a flat with a home loan; B rents and invests the difference in a Nifty 50 index fund. Each month, whoever's housing cost is lower invests the gap, so both spend exactly the same.

## Ground rules
- Free data and free tools only. No paid APIs.
- Page 1 (the calculator) is finished. Do not change its maths or UI without asking.
- The owner is strong in finance, newer to web development. Explain web, API, deployment and Git concepts briefly as you go.

## Working agreement
- Free data sources and free tooling only. Never introduce a paid API or service.
- The calculator's maths (`model_core.js`) and UI are frozen. Any change that could alter its outputs needs the owner's explicit approval first.
- The owner is strong in finance, newer to web development. When introducing a concept (Git, virtual environments, APIs, JSON schemas, CI, deployment), explain it in 2–3 plain sentences the first time.
- Work in small, reviewable steps. End every phase with a checkpoint summary: what was built, how it was verified, what's still uncertain.
- Never hardcode secrets. Never commit large data files. If a source's terms or rate limits are unclear, ask before scraping it.
- The owner doesn't run Git commands. Claude commits, and at the end of each phase pushes to the private GitHub repo `Ritanshu5Gupta/flat-vs-sip` via `gh`, only after all tests pass.

## Target product: three pages, one app
1. **Calculator**: the existing tool (`web/index.html`, maths in `web/model_core.js`). Smooth constant growth rates.
2. **Backtest** (`web/backtest.html`, built Phase 5): pick a start date and horizon; replay real historical paths for flat prices, fund NAV, rent, inflation and loan rates. Show nominal and inflation-adjusted results. Reads `web/data/market.json`, so it must be served over HTTP (`python -m http.server 8000 --directory web`, or the `web` entry in `.claude/launch.json`); opened as a file it shows how to do that.
3. **Monte Carlo** (`web/montecarlo.html`, built Phase 6b): thousands of paths from a two-pool block bootstrap of the same history, drift anchored on the user's inputs; P(renting wins) ± SE, fans, gap distribution, drift grid. Design and every figure: `docs/monte_carlo_design.md`.

## Architecture
- `web/`: the static site, the only folder that deploys. `web/model_core.js` is the single canonical engine; every page loads it.
- `web/data/market.json`: written there directly by the pipeline (no build step, so no second copy to drift). Small, committed.
- `pipeline/`: Python. Download, clean, validate, then write `web/data/market.json`. `pipeline/raw/` is a download cache, never committed.
- `pipeline/extract/`: one module per source; `python -m pipeline.extract` runs all, `python -m pipeline.extract.<name>` runs one. Raw responses cached once a day in `pipeline/raw/<source>/<date>.<ext>`; provenance in `pipeline/raw/manifest.json` (committed).
- `pipeline/transform/`: raw → `data/processed/panel_monthly.csv` + `panel_metadata.json`, `data/quality_report.md`, `data/charts/`. `python -m pipeline` runs extract then transform (one command); `python -m pipeline.transform` rebuilds from cached raw files only. The build fails if any quality check fails; `pipeline/transform/quality.py` is the single definition of the checks.
- `web/data/market.json`: written by `pipeline/transform/publish.py` only after every quality check passes; shape fixed by `web/data/market.schema.json`. `meta.git_commit` is the code commit it was built from (`git_dirty` true if there were uncommitted changes). Workflow: commit code, then run `python -m pipeline`, then commit the data.
- **One test command: `python -m pytest tests`.** It runs the extract and transform unit tests, the data-quality checks on the committed panel, the market.json schema/size/consistency tests, the Python-vs-JS parity tests (smooth inputs, real historical windows, loan-rate shocks; via Node) and the Node tests (`node --test "tests/*.test.js"`: calculator goldens and backtest checks, also runnable alone). `tests/engine.js` loads the engine and market data for the Node tests.
- Engine API (`web/model_core.js`): `simulate(p, {paths, reset, maxTenureYears})` (paths optional; without them the output is bit-identical to the frozen calculator), `backtest(params, market, 'YYYY-MM', years, options)`, `backtestAll(params, market, years, options)` → `{results, n, bWins, independent}`. Options: entryMode 'same flat'|'same deal', strict, spread, reset 'tenure'|'emi', maxTenureYears, rent/loan/costs 'historical'|'fixed', fund 'fund'|'fund_reg'.
- `web/styles.css` is the one stylesheet for every page: the calculator's original rules verbatim (moving them out of `index.html` was verified pixel-identical), then additions that use only new class names, then the shared site chrome. `web/site.js` fills the shared navigation bar (with "Data last updated" from market.json) and footer (not-advice and privacy lines) on every page. `web/about.html` and `web/data-sources.html` are the About and attribution pages.
- Tests also include `tests/test_browser.py`: Playwright smoke tests in Chromium, WebKit and Firefox (serves `web/` itself). CI (`.github/workflows/ci.yml`) runs `python -m pytest tests` on every push; `.github/workflows/monthly-data.yml` refreshes the data on the 15th of each month (and by hand), commits only if every check passes, and opens an issue on failure. `README.md` has the plain-language overview and the maintenance guide.
- Monte Carlo: `web/montecarlo.js` (simulator; reuses `simulate()` with paths), `web/montecarlo.worker.js` (Web Worker), `web/montecarlo.html`. Inputs: the `mc` block of market.json, built by `pipeline/mc/estimate.py` from the same rounded series the pages read. State lives in the page URL (inputs, seed, quality, single-flat risk).
- Design-doc provenance: `python -m pipeline.mc.design_report` regenerates every figure in `docs/monte_carlo_design.md` (generated blocks) and `docs/mc_design_numbers.json`, running the committed JS simulator through Node (`pipeline/mc/report.js`). `tests/test_design_doc.py` fails if the doc is stale. Regenerate after any change to the pipeline data or the simulator.
- Node tests load the page scripts through `new Function` (one shared scope, like a browser), not a `vm` sandbox: top-level names in a vm context are ~40× slower, which distorted timings.
- `pipeline/__init__.py` holds `__version__`; bump it when the pipeline's output can change.
- Phase prompts are saved verbatim in `docs/prompts/phase-N.md`.
- Pages stay static HTML/JS (no server). Re-run the pipeline monthly.
- `pipeline/sim.py` is a Python port of `model_core.js` for research only. It matches the JS tool to four decimals (A ₹3.6750 Cr, B ₹6.9395 Cr on base case). Keep a parity test.

## Decisions log
- Golden tests (`tests/golden.json`) lock final A/B, XIRR, break-even growth and yearly net-worth paths in both "after sale and tax" and "on paper" modes. Regenerating them needs the owner's approval, stated in the commit message.
- Phase 3: fund NAV = UTI Nifty 50 regular (100822) before Jan 2013, direct (120716) from Jan 2013, spliced at the overlap and labelled as a splice wherever shown.
- Phase 5: floating rates default to tenure extension, capped at a configurable maximum tenure; EMI is forced up if it no longer covers interest (no negative amortisation). Visible setting.
- Phase 5 acceptance: every win rate shows the count of independent (non-overlapping) windows next to it.
- CPI/rent chaining (Phase 3, confirmed; supersedes the 'Back 2011–12 → Current 2013 onward' wording): MoSPI's base-2012 'Current' Jan–May 2013 values are ~6% (housing) / ~3% (general) below both 'Back' and Current-from-June, which agree with each other. So Back runs to May 2013 and joins Current from Jun 2013 as is (same base); base 2024 is rescaled at its first month (Jan 2025) and its growth used from then. Linking at Jan 2013 would put a false +5.9% rent jump into Jun 2013. Confirmed by owner.
- Equity: niftyindices.com is never used (its terms bar automated collection). Fund NAV is the primary equity series. The stitched Nifty price CSVs are optional pre-2006 context, labelled secondary; not ingested.
- Extract truncation guard: every extractor declares (first period, must-reach period, frequency) and fails if the response starts late, ends early or has a gap. Protects against MoSPI enforcing its documented 10-record limit for token-less calls.
- Loan rate = repo + spread. Default spread = calculator loan rate minus latest repo (8.0% − 5.5% = 2.5%), configurable. Resets quarterly on the repo at the end of the previous quarter (EBLR practice). Months before Oct 2019 are labelled "approximation" in metadata (loans weren't repo-linked then).
- Rent growth = CPI housing pieces chained on month-on-month growth: Back (2011–12) → Current base 2012 (2013 onward) → base 2024 "actual rents" group 04.1 (from its start), linked at overlap months. Pay-commission HRA step(s) smoothed; raw and smoothed both kept.
- Rent step detection: month-on-month change above 3× the median absolute change of the previous 24 months, plus the same test on 3-month changes at 2.5× (the 2017 HRA rise was phased over Jul–Oct 2017 and never exceeds 3× in one month). Smoothing (owner's choice, Phase 4): growth inside the episode replaced by the median growth of the 12 surrounding months (6 each side, flagged months excluded); the excess (2.14%) is removed, not spread; all other months untouched. Long-run rent growth Jan 2011–Sep 2026: raw 5.02%, smoothed 4.88% a year. Jul 2021 and Jan 2024 (DA-linked HRA revisions) checked: no visible step, not smoothed.
- CPI cross-check: annual-average inflation of chained CPI vs QINN/QINR-implied, warning above 1.5 pp (2013 only: +3.6 pp). A warning, not a failure. Owner's ruling: the 2013 gap is a BIS-deflator difference; never adjust chained CPI toward the implied series.
- Before 2011 (Feb 2009–Dec 2010; the implied CPI starts at the first mid-quarter month, Feb 2009): cpi = BIS-implied CPI growth, flagged `fallback`; rent = cpi growth, flagged `proxy`.
- Every panel value carries a quality flag (`data/processed/panel_flags.csv`, run-length in market.json): real / interpolated (house and implied CPI between mid-quarter months) / approximation (loan_rate before Oct 2019) / proxy / fallback / smoothed. Monte Carlo stats use only real and smoothed values.
- market.json stats: house prices on published quarterly changes (×4 mean, ×2 vol), other series on monthly changes; correlations on quarterly changes of quarterly averages over the common window (2011Q2+).
- `pipeline/sim.py` now handles a zero loan rate as `model_core.js` does (found by the parity test).
- Backtest (Phase 5): loan rate in month m of a window = market loan_rate(start + m) − default spread + chosen spread; the first month's rate sets the opening EMI. A reset keeps the EMI and moves the end date (cap default 30 years from start) or, by setting, recomputes the EMI; EMI is forced up if it stops covering interest. Rent and running costs step yearly on the rent/CPI index, as the calculator steps on its fixed rates. Real = start-month rupees via chained CPI.
- Strict mode (owner's ruling, Phase 6a review) excludes only proxy and fallback months. 'approximation' (pre-Oct 2019 loan rates: a modelling rule, not missing data) and 'smoothed' (2017 rent) are allowed; the page notes when a window contains approximated loan rates.
- Win rates always show the independent-window count: greedy non-overlapping windows from the first valid start. Today: 1 at 10 and 15 years, 3 at 5 years.
- The prototype reproduction (25/25 at 15y, 61/85 at 10y) uses same deal, fixed 7% rent, 8% loan, 5% costs and the regular-plan fund (`tests/backtest.test.js`).
- Monte Carlo (Phase 6b, owner-approved design rev. 2): two pools (equity monthly, expected block 6; house/rent/CPI/repo in 3-month blocks ending at BIS mid-quarter months, expected block 12), Geltner α per path, single-flat risk 5% default, repo reflecting [3.5%, 9.5%], median calibration on the first 10,000 paths in every run (owner's decision, Phase 7: Precise exact, Standard within sampling error, Standard still a prefix of Precise; side runs reuse the main run's shifts), Standard 2,000 / Precise 10,000, chunks of 500 with cheap headline updates and a full summary every 2,000. AR-sieve is a sensitivity only. `Math.pow` in the frozen engine stays (owner's decision), so results are bit-identical within a JS engine family, display-identical across engines.
- Phase 6a design doc: property volatility gets Geltner-style de-smoothing of the appraisal/average-based index, plus a separate, labelled single-property-risk setting.

## Open questions (owner to decide later; calculator stays frozen meanwhile)
- Calculator default rent growth is 7% a year; measured rent growth Jan 2011–Sep 2026 is 4.88% a year (HRA excess removed; 5.02% raw).
- Calculator default flat-price growth is 7.3% a year; BIS house prices grew ~9.1% a year (annualised mean of quarterly log changes, 2009–2026).

## Phase 7 status (logged at the Phase 5 review; updated in Phase 7)
- Shared stylesheet: done. Calculator before/after: CSS move pixel-identical; remaining changes = shared nav bar (top), footer (bottom), two header link buttons removed (back to the original header). Dark-mode chart y-axis labels shift 2–3 px because Chart.js measures labels with whichever font has loaded; a fix (draw charts after fonts load) would touch the frozen calculator: owner to decide.
- Type hierarchy: proposal in `docs/proposals/type-hierarchy.css` (panel/section titles 17.5px on a 1.25× scale), NOT linked; owner to decide.
- Browser smoke tests: done (`tests/test_browser.py`), including identical Monte Carlo display across Chromium, WebKit and Firefox.
- Hosting: not deployed. Owner to choose (Vercel Hobby recommended for a free private-repo site while non-commercial; see the Phase 7 checkpoint). Nothing goes public without the owner's approval.
- Licensing open question: AMFI's website terms grant personal, non-commercial use; any commercial use needs AMFI's permission or another licensed NAV source (shown on `data-sources.html`).

## Data sources (tested)
| Series | Source | Notes |
|---|---|---|
| Index fund NAV, Apr 2006+ (primary equity series) | `https://api.mfapi.in/mf/{scheme_code}` (`pipeline/extract/mfapi.py`). Fallback, never downloaded by default: AMFI archive github.com/captn3m0/historical-mf-data release `funds.db.zst` (~380 MB, SQLite) | Schemes: 100822 UTI Nifty 50 regular growth; 120716 direct growth (2013+); 100868 HDFC Liquid growth. mfapi has no published terms; "no rate limiting" stated; one call per scheme per run. |
| Nifty 50 price, Jun 2000+ (secondary, not ingested) | Stitched from GitHub CSVs (rbhatia46/Anomalies-Nifty50-LSTM-Autoencoder, kashyap1429/NIFTY_50_Data_Analysis, technovusin/nifty50-historical-data 1-min files) | Cross-checked; overlaps agree within 0.25%. Never use niftyindices.com. |
| Flat prices, Q1 2009+ | FRED `QINN628BIS` (nominal), `QINR628BIS` (real). CSV: `https://fred.stlouisfed.org/graph/fredgraph.csv?id=QINN628BIS` | BIS series, big cities, quarterly averages, dated at quarter start (`pipeline/extract/fred.py`). Cite BIS. |
| Inflation | Implied: QINN628BIS / QINR628BIS × 100 | Avg ~5.7% a year 2009–2026. |
| CPI urban general + rent, Jan 2011+ | MoSPI `api.mospi.gov.in/api/cpi/getCPIIndex` (base 2012) and `getCPIData` (base 2024, one call per year), no token (`pipeline/extract/mospi.py`) | Same open endpoints MoSPI's own MCP server uses. Server needs legacy TLS renegotiation. Base 2012 to Dec 2025, base 2024 from Jan 2025. 2018 rent jump ≈ 7th Pay Commission HRA step. |
| Repo rate, daily, Apr 2001+ | BIS central bank policy rates `stats.bis.org/api/v1/data/WS_CBPOL/D.IN` (`pipeline/extract/repo_rate.py`) | BIS compiles from RBI; official repo rate from 3 Apr 2001. Stored as decimal. Cite BIS. Home-loan spread over repo still to decide. |
| City-level flat prices (optional) | RBI house price index (around 10 cities) on DBIE | Not tested. |

## Security exceptions
- **MoSPI legacy TLS** (`pipeline/extract/common.py`, `legacy_tls=True`, used only by `pipeline/extract/mospi.py`): api.mospi.gov.in doesn't support RFC 5746 secure renegotiation, which OpenSSL 3 requires by default. We set `OP_LEGACY_SERVER_CONNECT` for MoSPI requests only; certificate and hostname checks stay on. Risk is low (public read-only data, no credentials sent). Remove it once `python -c "import urllib.request as u; u.urlopen('https://api.mospi.gov.in/')"` succeeds.

## Known data issues already handled
- Mutual fund face-value changes (e.g. HDFC Liquid ×100 on 30 Aug 2015). `pipeline.py` detects one-day jumps >5× and splices.

## Rent approach (agreed direction)
- User enters today's rent for their own flat (locality level). History only supplies rent **growth** (CPI housing, optionally a city or state series), plus an optional "my area vs average" adjustment slider.
- No locality-level rent database is needed or planned.

## Backtest results (base case)
- Prototype settings (same deal, fixed rent/loan/costs): 15-year windows, starts 2009–2011: renting ahead in 25/25. 10-year windows, starts 2009–2016: 61/85. Buying won only for 2009–10 entries.
- Page defaults (same flat, all historical): 25/25 and 62/85. Historical loan rates (EBLR rule, mostly above 8% in 2009–2019) add 2 renting wins; same-flat scaling (2009 price-to-rent 22× vs 42× today) takes 1 back.
- Each count rests on ONE independent window. A's outcome spread across start dates was ~2.7×, B's ~1.9×. Entry timing hits the buyer harder.

## Next steps
1. Set up the repo and a Python environment. Make the pipeline download FRED, AMFI/mfapi and MoSPI data itself.
2. Ingest CPI housing for rent growth, and repo-based loan-rate paths.
3. Write `data/market.json` and a parity test (Python vs JS).
4. Build the Backtest page (done, Phase 5), then the Monte Carlo page (done, Phase 6b).
