Phase 2: build the extract layer. One module per source in pipeline/extract/.

Sources (details and IDs are in CLAUDE.md):
- FRED: QINN628BIS and QINR628BIS via the public fredgraph.csv endpoint (no API key).
- Mutual fund NAVs for schemes 100822, 120716, 100868 from api.mfapi.in (approved; cache it, at most a few calls a month). The AMFI historical-mf-data SQLite release is a documented fallback only, never downloaded by default.
- MoSPI CPI: all-India urban general index and the housing sub-index, monthly, from 2011. Try the no-login routes first (CSV downloads on cpi.mospi.gov.in, the MoSPI MCP server). Don't register for the token API without asking me. If it's needed, plan how credentials would be stored as a GitHub Actions secret.
- RBI policy repo rate history. Find an official, free, downloadable source. If only a web table exists, tell me before scraping.
- Nifty 50: do NOT use niftyindices.com (its terms bar automated collection). Fund NAV is the primary equity series. The stitched Nifty price series from public GitHub CSVs (see CLAUDE.md) is optional context for pre-2006 history only, labelled as secondary.

Every extractor must:
- Save the untouched response to pipeline/raw/<source>/<YYYY-MM-DD>.<ext>.
- Write a manifest entry: source, URL, fetched_at, row count, first and last date, SHA-256 checksum.
- Retry with backoff on network errors, time out sensibly, and fail loudly with a clear message, never silently.
- Be runnable alone (e.g. python -m pipeline.extract.fred).

Acceptance criteria:
- Running all extractors produces raw files plus pipeline/raw/manifest.json. The manifest is small, so commit it; the raw files stay ignored.
- Running twice in a day reuses the cache instead of re-downloading.
- Unit tests cover parsing for each source using small saved sample files, so the tests don't need the internet.

Checkpoint: a table of each source — reachable or not, coverage, any terms-of-use concerns. Explain what an API and an HTTP request are, briefly.
