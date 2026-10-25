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
2. **Backtest**: pick a start date and horizon; replay real historical paths for flat prices, fund NAV, rent, inflation and loan rates. Show nominal and inflation-adjusted results.
3. **Monte Carlo**: thousands of random paths using volatility and correlation estimated from the same data; show the distribution and the probability that renting wins.

## Architecture
- `web/`: the static site, the only folder that deploys. `web/model_core.js` is the single canonical engine; every page loads it.
- `web/data/market.json`: written there directly by the pipeline (no build step, so no second copy to drift). Small, committed.
- `pipeline/`: Python. Download, clean, validate, then write `web/data/market.json`. `pipeline/raw/` is a download cache, never committed.
- `tests/`: `node --test "tests/*.test.js"` runs golden-output tests that lock the calculator's numbers; Python-vs-JS parity test to come.
- Pages stay static HTML/JS (no server). Re-run the pipeline monthly.
- `pipeline/sim.py` is a Python port of `model_core.js` for research only. It matches the JS tool to four decimals (A ₹3.6750 Cr, B ₹6.9395 Cr on base case). Keep a parity test.

## Decisions log
- Golden tests (`tests/golden.json`) lock final A/B, XIRR, break-even growth and yearly net-worth paths in both "after sale and tax" and "on paper" modes. Regenerating them needs the owner's approval, stated in the commit message.
- Phase 3: fund NAV = UTI Nifty 50 regular (100822) before Jan 2013, direct (120716) from Jan 2013, spliced at the overlap and labelled as a splice wherever shown.
- Phase 5: floating rates default to tenure extension, capped at a configurable maximum tenure; EMI is forced up if it no longer covers interest (no negative amortisation). Visible setting.
- Phase 5 acceptance: every win rate shows the count of independent (non-overlapping) windows next to it.
- Phase 6a design doc: property volatility gets Geltner-style de-smoothing of the appraisal/average-based index, plus a separate, labelled single-property-risk setting.

## Data sources (tested)
| Series | Source | Notes |
|---|---|---|
| Nifty 50 price, Jun 2000+ | Stitched from GitHub CSVs (rbhatia46/Anomalies-Nifty50-LSTM-Autoencoder, kashyap1429/NIFTY_50_Data_Analysis, technovusin/nifty50-historical-data 1-min files) | Cross-checked; overlaps agree within 0.25%. Replace with NSE TRI download if reachable. |
| Index fund NAV, Apr 2006+ | AMFI archive: github.com/captn3m0/historical-mf-data release `funds.db.zst` (~380 MB, SQLite). Live alternative: `https://api.mfapi.in/mf/{scheme_code}` | Schemes: 100822 UTI Nifty 50 regular growth; 120716 direct growth (2013+); 100868 HDFC Liquid growth. |
| Flat prices, Q1 2009+ | FRED `QINN628BIS` (nominal), `QINR628BIS` (real). CSV: `https://fred.stlouisfed.org/graph/fredgraph.csv?id=QINN628BIS` | BIS series, big cities, quarterly averages. Pipeline log-interpolates to monthly. |
| Inflation | Implied: QINN628BIS / QINR628BIS × 100 | Avg ~5.7% a year 2009–2026. |
| Rent growth | MoSPI CPI housing index (2012 base, from 2011). MoSPI API or MCP server (`https://mcp.mospi.gov.in/`) | Not ingested yet. Check for step jumps around pay-commission HRA revisions before using. |
| Loan rates | RBI repo history + spread (home loans repo-linked since Oct 2019) | No clean free series yet. Check RBI DBIE lending-rate tables. |
| City-level flat prices (optional) | RBI house price index (around 10 cities) on DBIE | Not tested. |

## Known data issues already handled
- Mutual fund face-value changes (e.g. HDFC Liquid ×100 on 30 Aug 2015). `pipeline.py` detects one-day jumps >5× and splices.

## Rent approach (agreed direction)
- User enters today's rent for their own flat (locality level). History only supplies rent **growth** (CPI housing, optionally a city or state series), plus an optional "my area vs average" adjustment slider.
- No locality-level rent database is needed or planned.

## First backtest results (base case, real flat and fund paths)
- 15-year windows, starts 2009–2011: renting ahead in 25/25.
- 10-year windows, starts 2009–2016: renting ahead in 61/85. Buying won only for 2009–11 property-boom entries.
- A's outcome spread across start dates was ~2.7×, B's ~1.9×. Entry timing hits the buyer harder.

## Next steps
1. Set up the repo and a Python environment. Make the pipeline download FRED, AMFI/mfapi and MoSPI data itself.
2. Ingest CPI housing for rent growth, and repo-based loan-rate paths.
3. Write `data/market.json` and a parity test (Python vs JS).
4. Build the Backtest page, then the Monte Carlo page.
