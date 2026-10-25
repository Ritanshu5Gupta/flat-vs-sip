# Data quality report

Generated 2026-10-26T02:29:30+05:30. Panel Apr 2001 to Sep 2026, 306 months, 11 series.

**Result: ALL CHECKS PASSED** (42/42 checks pass)

## Checks

| | Check | Series | Detail |
|---|---|---|---|
| ✅ | no gaps | `fund` | 2006-04 to 2026-09 |
| ✅ | fresh | `fund` | latest 2026-09, 0 months old (max 1) |
| ✅ | no gaps | `fund_reg` | 2006-04 to 2026-09 |
| ✅ | fresh | `fund_reg` | latest 2026-09, 0 months old (max 1) |
| ✅ | no gaps | `liquid` | 2006-04 to 2026-09 |
| ✅ | fresh | `liquid` | latest 2026-09, 0 months old (max 1) |
| ✅ | no gaps | `house_idx` | 2009-02 to 2026-02 |
| ✅ | fresh | `house_idx` | latest 2026-02, 7 months old (max 9) |
| ✅ | no gaps | `house_real_idx` | 2009-02 to 2026-02 |
| ✅ | fresh | `house_real_idx` | latest 2026-02, 7 months old (max 9) |
| ✅ | no gaps | `cpi` | 2009-02 to 2026-09 |
| ✅ | fresh | `cpi` | latest 2026-09, 0 months old (max 2) |
| ✅ | no gaps | `cpi_implied` | 2009-02 to 2026-02 |
| ✅ | fresh | `cpi_implied` | latest 2026-02, 7 months old (max 9) |
| ✅ | no gaps | `rent_idx_raw` | 2009-02 to 2026-09 |
| ✅ | fresh | `rent_idx_raw` | latest 2026-09, 0 months old (max 2) |
| ✅ | no gaps | `rent_idx` | 2009-02 to 2026-09 |
| ✅ | fresh | `rent_idx` | latest 2026-09, 0 months old (max 2) |
| ✅ | no gaps | `repo` | 2001-04 to 2026-09 |
| ✅ | fresh | `repo` | latest 2026-09, 0 months old (max 1) |
| ✅ | no gaps | `loan_rate` | 2001-07 to 2026-09 |
| ✅ | fresh | `loan_rate` | latest 2026-09, 0 months old (max 1) |
| ✅ | monthly move in bounds | `fund` | bound -35% to +35%; range -26.42% to +27.56% |
| ✅ | monthly move in bounds | `fund_reg` | bound -35% to +35%; range -26.42% to +27.56% |
| ✅ | monthly move in bounds | `liquid` | bound +0% to +2%; range +0.23% to +0.91% |
| ✅ | monthly move in bounds | `house_idx` | bound -6% to +6%; range -0.41% to +2.86% |
| ✅ | monthly move in bounds | `house_real_idx` | bound -6% to +6%; range -1.15% to +1.95% |
| ✅ | monthly move in bounds | `cpi` | bound -3% to +3%; range -1.48% to +2.67% |
| ✅ | monthly move in bounds | `rent_idx` | bound -3% to +3%; range -0.71% to +1.28% |
| ✅ | monthly move in bounds | `repo` | bound -1.5 pts to +1.5 pts; range -1.00 pts to +0.75 pts |
| ✅ | fund vs fund_reg return correlation | `fund` | 0.9999995 on 164 months from 2013 (where they differ); min 0.99 |
| ✅ | quality flag on every value | `fund` | real 246 |
| ✅ | quality flag on every value | `fund_reg` | real 246 |
| ✅ | quality flag on every value | `liquid` | real 246 |
| ✅ | quality flag on every value | `house_idx` | interpolated 136, real 69 |
| ✅ | quality flag on every value | `house_real_idx` | interpolated 136, real 69 |
| ✅ | quality flag on every value | `cpi` | real 189, fallback 23 |
| ✅ | quality flag on every value | `cpi_implied` | interpolated 136, real 69 |
| ✅ | quality flag on every value | `rent_idx_raw` | real 189, proxy 23 |
| ✅ | quality flag on every value | `rent_idx` | real 185, proxy 23, smoothed 4 |
| ✅ | quality flag on every value | `repo` | real 306 |
| ✅ | quality flag on every value | `loan_rate` | approximation 219, real 84 |

## Coverage

| Series | From | To | Months | Definition |
|---|---|---|---|---|
| `fund` | 2006-04 | 2026-09 | 246 | UTI Nifty 50 Index Fund NAV (growth): regular plan (100822) to 2 Jan 2013, then direct plan (120716) chain-linked. SPLICED: regular before 2013, direct after. |
| `fund_reg` | 2006-04 | 2026-09 | 246 | UTI Nifty 50 Index Fund, regular plan (100822) throughout. Alternative to fund. |
| `liquid` | 2006-04 | 2026-09 | 246 | HDFC Liquid Fund, regular growth (100868), face-value change spliced. |
| `house_idx` | 2009-02 | 2026-02 | 205 | BIS residential property prices, India, nominal (FRED QINN628BIS), 2010=100. Quarterly averages placed at mid-quarter month, log-interpolated monthly. |
| `house_real_idx` | 2009-02 | 2026-02 | 205 | As house_idx, real (FRED QINR628BIS). |
| `cpi` | 2009-02 | 2026-09 | 212 | MoSPI CPI urban general, chained on growth: base 2012 Back (2011 to May 2013), Current (from Jun 2013), base 2024 (from Jan 2025). Base-2012 scale. FALLBACK before 2011-01: cpi_implied growth. |
| `cpi_implied` | 2009-02 | 2026-02 | 205 | house_idx / house_real_idx x 100: the deflator BIS used. Cross-check only. |
| `rent_idx_raw` | 2009-02 | 2026-09 | 212 | MoSPI CPI urban housing (base 2012), then base-2024 group 04.1 'Actual rental payments', chained like cpi. PROXY before 2011-01: cpi growth. |
| `rent_idx` | 2009-02 | 2026-09 | 212 | rent_idx_raw with the excess growth of pay-commission HRA step(s) removed (see rent_steps). |
| `repo` | 2001-04 | 2026-09 | 306 | RBI policy repo rate, last value of each month, decimal (BIS WS_CBPOL D.IN). |
| `loan_rate` | 2001-07 | 2026-09 | 303 | repo at end of previous quarter + 0.0250 spread, reset quarterly. APPROXIMATION before 2019-10 (loans were not repo-linked). |

## Quality flags (months per series)

| Series | approximation | fallback | interpolated | proxy | real | smoothed |
|---|---|---|---|---|---|---|
| `fund` |  |  |  |  | 246 |  |
| `fund_reg` |  |  |  |  | 246 |  |
| `liquid` |  |  |  |  | 246 |  |
| `house_idx` |  |  | 136 |  | 69 |  |
| `house_real_idx` |  |  | 136 |  | 69 |  |
| `cpi` |  | 23 |  |  | 189 |  |
| `cpi_implied` |  |  | 136 |  | 69 |  |
| `rent_idx_raw` |  |  |  | 23 | 189 |  |
| `rent_idx` |  |  |  | 23 | 185 | 4 |
| `repo` |  |  |  |  | 306 |  |
| `loan_rate` | 219 |  |  |  | 84 |  |

## Splices and links

| Series | Where | Factor | Note |
|---|---|---|---|
| liquid | 2015-08-30 | ×100.0421 | face-value change, earlier NAVs rescaled |
| fund (regular -> direct) | 2013-01-02 | ×0.999995 | chain-linked |
| cpi | 2013-06 | ×1.0 | joined, same base |
| cpi | 2025-01 | ×1.878018 | rescaled at overlap |
| rent_idx | 2013-06 | ×1.0 | joined, same base |
| rent_idx | 2025-01 | ×1.818363 | rescaled at overlap |

## Rent step jumps (HRA)

| Episode | Excess growth removed | Growth used instead | Median of |
|---|---|---|---|
| 2017-07 to 2017-10 | 2.14% | 0.563% a month | 12 surrounding months |

Long-run rent growth Jan 2011 to Sep 2026: raw 5.02% a year, with the HRA excess removed 4.88% a year (CPI 5.37%). Checked Jul 2021 and Jan 2024 (DA-linked HRA revisions): no visible step, not smoothed.

![Rent before and after](charts/rent_before_after.png)

## Chained CPI vs implied CPI

Annual-average inflation (each year's average index vs the previous year's). Flag = gap above 1.5 pp (a warning, not a failure). Accepted: the 2013 gap is a difference in the deflator BIS used; our chained MoSPI CPI is not adjusted toward it.

| Year | Chained CPI | Implied | Gap (pp) | Flag |
|---|---|---|---|---|
| 2011 | 7.71% | 9.73% | -2.02 | ⚠️ |
| 2012 | 8.74% | 7.53% | +1.22 |  |
| 2013 | 9.91% | 6.34% | +3.57 | ⚠️ |
| 2014 | 5.99% | 6.68% | -0.69 |  |
| 2015 | 4.24% | 4.84% | -0.60 |  |
| 2016 | 4.22% | 4.97% | -0.75 |  |
| 2017 | 3.31% | 3.34% | -0.03 |  |
| 2018 | 4.18% | 3.92% | +0.26 |  |
| 2019 | 4.63% | 3.78% | +0.85 |  |
| 2020 | 6.62% | 6.55% | +0.07 |  |
| 2021 | 5.56% | 5.22% | +0.34 |  |
| 2022 | 6.40% | 6.64% | -0.24 |  |
| 2023 | 5.49% | 5.64% | -0.16 |  |
| 2024 | 4.40% | 4.93% | -0.53 |  |
| 2025 | 2.43% | 2.31% | +0.12 |  |

![CPI chained vs implied](charts/cpi_chained_vs_implied.png)

## Loan rate

Spread 2.50 pts (calculator loan rate 0.08 minus latest repo 0.055 on 2026-10-19). Before 2019-10 the series is an approximation.

![Loan rate vs repo](charts/loan_rate_vs_repo.png)
