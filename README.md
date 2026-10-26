# Flat vs SIP

Should you buy a flat with a home loan, or rent and invest the difference in a Nifty 50 index fund? This free, educational tool lets you compare the two with your own numbers.

## How this works

Two people start with the same savings and spend exactly the same amount every month.
- **A** buys a flat: down payment, purchase costs, EMIs, maintenance.
- **B** rents a similar flat and puts the money A spends on the flat into an index fund.

Whoever's housing costs less in a month invests the difference, so it's a fair race: same money in, different choices. At the end we compare what each owns, after selling costs and tax.

There are three pages:
- **Calculator.** Your assumptions (flat price growth, rent increases, fund returns), grown smoothly.
- **Backtest.** What would actually have happened from a past start date, using real flat prices, fund returns, rents, inflation and loan rates since 2009.
- **Monte Carlo.** Thousands of possible futures. Each is built from the real ups and downs of 2006–2026, then centred on your assumptions. It shows how often renting comes out ahead, and by how much.

**Where the numbers come from:** flat prices from the Bank for International Settlements (via FRED), rent and inflation from India's statistics ministry (MoSPI), the RBI repo rate (via the BIS), and index-fund prices published by AMFI. The data is refreshed every month, and a refresh is only published if every automated quality check passes.

**What it isn't:** investment advice. It doesn't know your situation, and history only covers about one property cycle. Use it to see which assumptions matter most. Nothing you type leaves your browser.

## How to maintain

Everything below runs on free tools. The usual monthly job runs by itself.

**Every month (automatic).** On the 15th, the "Monthly data refresh" workflow on GitHub (Actions tab):
1. downloads fresh data;
2. rebuilds `web/data/market.json`;
3. regenerates the figures in `docs/monte_carlo_design.md`;
4. runs every test;
5. commits the new data only if all of that passed.

If anything fails, nothing is published (the site keeps last month's data) and GitHub opens an issue with the logs. To run it by hand, go to Actions → Monthly data refresh → Run workflow. Untick "publish" for a dry run.

**Every push (automatic).** The "CI" workflow runs every test: Python, JavaScript, and the pages in Chromium, Safari's WebKit and Firefox. A red cross in the Actions tab means something broke.

**On your computer:**

| Task | Command (from the project folder) |
|---|---|
| Set up once | `python -m venv .venv`, then `.venv\Scripts\python -m pip install -r pipeline/requirements.txt`, then `.venv\Scripts\python -m playwright install chromium webkit firefox` |
| Refresh data | `.venv\Scripts\python -m pipeline` |
| Rebuild from cached downloads only | `.venv\Scripts\python -m pipeline.transform` |
| Regenerate the design-doc figures | `.venv\Scripts\python -m pipeline.mc.design_report` |
| Run every test | `.venv\Scripts\python -m pytest tests` |
| View the pages | `.venv\Scripts\python -m http.server 8000 --directory web`, then open http://localhost:8000 |

**Where things live.** `web/` is the website, the only folder that's deployed. `pipeline/` downloads and checks the data. `tests/` holds the tests. `data/` holds the cleaned panel and `data/quality_report.md`. `docs/` holds the design notes and each phase's brief. `CLAUDE.md` is the project brief, with the full decisions log.

**If the monthly refresh fails.** Open the issue it created. The usual causes:
- **A source changed its format, or was late.** The extract step names the source and saves the bad response as a `.bad` file.
- **A quality check failed.** Read `data/quality_report.md`.
- **MoSPI's server.** It needs a legacy TLS setting (see "Security exceptions" in `CLAUDE.md`).

Fix, then run the workflow by hand.

**Rules worth keeping.**
- The calculator's maths (`web/model_core.js`) is frozen; golden tests guard it.
- Use free data and tools only.
- Never commit large data files.
- Every figure in the design doc must come from code (a test enforces this).
