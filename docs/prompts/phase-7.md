Phase 6b approved. Calibrate on the first 10,000 paths (keeps the prefix property, makes Precise exact). Report the new Standard and Precise P and median CAGRs, and confirm Standard is still under 1.5 s.

Phase 7: integrate, harden, deploy, automate. Save to docs/prompts/phase-7.md.

INTEGRATE
- One shared stylesheet for all three pages. Before/after screenshots of the calculator at 1440 px and 390 px, light and dark; any visual difference must be zero or explained and approved by me.
- Shared navigation that doesn't wrap awkwardly at 1,024–1,180 px.
- Type hierarchy: show me before/after screenshots of a proposed fix for both pages, and let me decide. Don't apply it without my OK.
- "Data last updated" on every page, read from market.json meta.

TRUST AND COMPLIANCE
- Footer and an About page: "Educational model, not investment advice", in plain language. No personalised recommendations.
- Data attribution page: BIS (via FRED), MoSPI, RBI (via BIS), AMFI (via mfapi.in), each with the dates covered and the terms we rely on.
- Privacy line: no data leaves the browser; inputs are saved locally.

TESTS
- Playwright smoke tests (free) on Chromium, WebKit and Firefox: each page loads with no console errors, calculator shows ₹3.67 Cr / ₹6.94 Cr, backtest default headline matches Node, Monte Carlo Standard at the default seed shows identical displayed figures in all three engines.
- GitHub Actions CI: run all Python, JS and browser tests on every push.

DEPLOY (stop and ask me before anything goes public)
- Compare GitHub Pages and Vercel's free tier for our case (static site, private repo, possible future commercial use). Check current terms, recommend one, and explain the private/public repo implications.
- After my approval, walk me through it. I'll handle any account logins.

AUTOMATE
- Monthly GitHub Actions workflow (plus manual trigger): extract → transform → tests → publish market.json. Publish only if every check passes. On failure, keep the last good data live and open a GitHub issue with the failure details. Confirm MoSPI's TLS exception works on GitHub's runners.
- README: a one-page "How this works" for non-technical users and a "How to maintain" section for me.

Checkpoint: the calculator before/after comparison, the type-hierarchy options, cross-browser smoke test results, the hosting recommendation, and the CI run result. Explain hosting, CI/CD and scheduled jobs in plain terms.
