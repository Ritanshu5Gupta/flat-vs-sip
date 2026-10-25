"""Data-quality checks on the monthly panel, data/quality_report.md and the review charts.

checks() is the single definition of 'clean'; build.py fails the pipeline on it and
tests/test_data_quality.py asserts it on the committed panel."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / 'data' / 'quality_report.md'
CHARTS = ROOT / 'data' / 'charts'

# month-on-month bounds: ('pct', lo, hi) on % change, ('diff', lo, hi) on absolute change
BOUNDS = {
    'fund': ('pct', -0.35, 0.35), 'fund_reg': ('pct', -0.35, 0.35), 'liquid': ('pct', 0.0, 0.02),
    'house_idx': ('pct', -0.06, 0.06), 'house_real_idx': ('pct', -0.06, 0.06),
    'cpi': ('pct', -0.03, 0.03), 'rent_idx': ('pct', -0.03, 0.03), 'repo': ('diff', -0.015, 0.015),
}
# most months the latest value may trail the panel's last month. FRED/BIS publishes a quarter's
# average ~3 months after it ends, and we date it mid-quarter, so up to 9 months is normal there.
MAX_AGE = {'fund': 1, 'fund_reg': 1, 'liquid': 1, 'repo': 1, 'loan_rate': 1,
           'cpi': 2, 'rent_idx_raw': 2, 'rent_idx': 2, 'house_idx': 9, 'house_real_idx': 9, 'cpi_implied': 9}
MIN_CORR = 0.99
MOSPI_START = '2011-01'
CPI_DIVERGENCE_PP = 1.5


FLAGS = {'real', 'interpolated', 'approximation', 'proxy', 'fallback', 'smoothed'}


def checks(p, flags):
    """[(check, series, ok, detail)] for every rule. Never raises."""
    out = []
    end = p.index[-1].to_period('M')
    for c in p:
        s = p[c]
        window = s.loc[s.first_valid_index():s.last_valid_index()]
        gaps = window[window.isna()].index
        out.append(('no gaps', c, len(gaps) == 0,
                    f'{window.index[0]:%Y-%m} to {window.index[-1]:%Y-%m}' + (f'; missing {[f"{d:%Y-%m}" for d in gaps[:5]]}' if len(gaps) else '')))
        age = (end - s.last_valid_index().to_period('M')).n
        out.append(('fresh', c, age <= MAX_AGE[c], f'latest {s.last_valid_index():%Y-%m}, {age} months old (max {MAX_AGE[c]})'))
    for c, (kind, lo, hi) in BOUNDS.items():
        ch = (p[c].pct_change(fill_method=None) if kind == 'pct' else p[c].diff()).dropna()
        bad = ch[(ch < lo) | (ch > hi)]
        unit = '%' if kind == 'pct' else ' pts'
        worst = f'range {ch.min()*100:+.2f}{unit} to {ch.max()*100:+.2f}{unit}'
        out.append(('monthly move in bounds', c, bad.empty,
                    f'bound {lo*100:+g}{unit} to {hi*100:+g}{unit}; {worst}' + (f'; breaches {[f"{d:%Y-%m}" for d in bad.index[:5]]}' if len(bad) else '')))
    r = p[['fund', 'fund_reg']]['2013-01':].pct_change(fill_method=None).dropna()
    corr = r.corr().iloc[0, 1]
    out.append(('fund vs fund_reg return correlation', 'fund', corr > MIN_CORR, f'{corr:.7f} on {len(r)} months from 2013 (where they differ); min {MIN_CORR}'))
    for c in p:
        has, flag = p[c].notna(), flags[c]
        bad = (has & ~flag.isin(FLAGS)) | (~has & flag.notna())
        out.append(('quality flag on every value', c, not bad.any(), ', '.join(f'{k} {v}' for k, v in flag.value_counts().items())))
    return out


def cpi_divergence(p):
    """Annual-average inflation (year's mean index / previous year's mean) from chained CPI vs the
    BIS-implied deflator, for calendar years where both series have all 12 months."""
    d = p[['cpi', 'cpi_implied']].dropna()
    a = d.groupby(d.index.year).agg(['mean', 'count'])
    a = a[(a.xs('count', axis=1, level=1) == 12).all(axis=1)].xs('mean', axis=1, level=1)
    g = (a / a.shift(1) - 1).dropna() * 100
    g['diff_pp'] = g['cpi'] - g['cpi_implied']
    g['flag'] = g['diff_pp'].abs() > CPI_DIVERGENCE_PP
    return g


def charts(p):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    CHARTS.mkdir(parents=True, exist_ok=True)
    BLUE, ORANGE, INK, INK2, GRID, BG = '#2a78d6', '#eb6834', '#0b0b0b', '#52514e', '#e4e3df', '#fcfcfb'
    plt.rcParams.update({'figure.facecolor': BG, 'axes.facecolor': BG, 'axes.edgecolor': GRID, 'axes.labelcolor': INK2,
                         'xtick.color': INK2, 'ytick.color': INK2, 'text.color': INK, 'font.size': 10,
                         'axes.spines.top': False, 'axes.spines.right': False, 'axes.grid': True,
                         'grid.color': GRID, 'grid.linewidth': 0.8, 'legend.frameon': False})

    def lines(ax, series, title, ylabel):
        for s, label, color, style in series:
            s = s.dropna()
            ax.plot(s.index, s.values, color=color, lw=2, ls=style, label=label)
        ax.set_title(title, loc='left', fontsize=11, color=INK)
        ax.set_ylabel(ylabel)
        ax.legend(loc='best')

    yoy = lambda s: (s / s.shift(12) - 1) * 100
    paths = {}

    fig, (a, b) = plt.subplots(2, 1, figsize=(9, 7), sharex=True)
    lines(a, [(p.rent_idx_raw, 'raw (chained CPI housing)', ORANGE, '-'), (p.rent_idx, 'smoothed', BLUE, '-')],
          'Rent index, before and after removing the HRA step excess', 'index')
    lines(b, [(yoy(p.rent_idx_raw), 'raw', ORANGE, '-'), (yoy(p.rent_idx), 'smoothed', BLUE, '-')],
          'Rent growth, year on year', '% a year')
    fig.tight_layout(); paths['rent'] = CHARTS / 'rent_before_after.png'; fig.savefig(paths['rent'], dpi=130); plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4))
    lines(ax, [(p.loan_rate * 100, 'home-loan rate (repo + spread, quarterly reset)', BLUE, '-'),
               (p.repo * 100, 'repo rate', ORANGE, '-')], 'Home-loan rate vs repo rate', '% a year')
    ax.axvspan(p.index[0], pd.Timestamp('2019-10-01'), color=GRID, alpha=0.5, lw=0)
    ax.text(pd.Timestamp('2003-01-01'), ax.get_ylim()[0] + 0.3, 'before Oct 2019: approximation (loans not repo-linked)', color=INK2, fontsize=9)
    fig.tight_layout(); paths['loan'] = CHARTS / 'loan_rate_vs_repo.png'; fig.savefig(paths['loan'], dpi=130); plt.close(fig)

    g = cpi_divergence(p)
    fig, (a, b) = plt.subplots(2, 1, figsize=(9, 6.5), sharex=True, gridspec_kw={'height_ratios': [3, 2]})
    lines(a, [(yoy(p.cpi), 'chained MoSPI CPI (urban)', BLUE, '-'), (yoy(p.cpi_implied), 'implied by BIS nominal / real', ORANGE, '-')],
          'Inflation: chained CPI vs implied CPI', '% a year')
    diff = (yoy(p.cpi) - yoy(p.cpi_implied)).dropna()
    b.bar(diff.index, diff.values, width=25, color=[ORANGE if abs(v) > CPI_DIVERGENCE_PP else BLUE for v in diff.values])
    for y in (-CPI_DIVERGENCE_PP, CPI_DIVERGENCE_PP):
        b.axhline(y, color=INK2, lw=1, ls='--')
    b.set_title(f'Gap, chained minus implied (dashed: ±{CPI_DIVERGENCE_PP} pp flag line; orange bars exceed it)', loc='left', fontsize=11, color=INK)
    b.set_ylabel('pp')
    fig.tight_layout(); paths['cpi'] = CHARTS / 'cpi_chained_vs_implied.png'; fig.savefig(paths['cpi'], dpi=130); plt.close(fig)
    return paths


def report(p, flags, meta, results):
    ok = all(r[2] for r in results)
    rel = lambda path: path.relative_to(REPORT.parent).as_posix()
    paths = charts(p)
    L = [f'# Data quality report', '',
         f"Generated {meta['generated_at']}. Panel {p.index[0]:%b %Y} to {p.index[-1]:%b %Y}, {len(p)} months, {p.shape[1]} series.", '',
         f"**Result: {'ALL CHECKS PASSED' if ok else 'FAILED'}** ({sum(r[2] for r in results)}/{len(results)} checks pass)", '',
         '## Checks', '', '| | Check | Series | Detail |', '|---|---|---|---|']
    L += [f"| {'✅' if r[2] else '❌'} | {r[0]} | `{r[1]}` | {r[3]} |" for r in results]
    L += ['', '## Coverage', '', '| Series | From | To | Months | Definition |', '|---|---|---|---|---|']
    for c in p:
        s = p[c].dropna()
        L.append(f"| `{c}` | {s.index[0]:%Y-%m} | {s.index[-1]:%Y-%m} | {len(s)} | {meta['columns'][c]} |")
    L += ['', '## Quality flags (months per series)', '', '| Series | ' + ' | '.join(sorted(FLAGS)) + ' |', '|---|' + '---|' * len(FLAGS)]
    for c in p:
        n = flags[c].value_counts()
        L.append(f'| `{c}` | ' + ' | '.join(str(n.get(k, '')) for k in sorted(FLAGS)) + ' |')
    L += ['', '## Splices and links', '', '| Series | Where | Factor | Note |', '|---|---|---|---|']
    L += [f"| {x['series']} | {x['date']} | ×{x['factor']} | face-value change, earlier NAVs rescaled |" for x in meta['face_value_splices']]
    L += [f"| {x['series']} | {x.get('link_date') or x.get('link_month')} | ×{x['factor']} | {x.get('how', 'chain-linked')} |" for x in meta['links']]
    L += ['', '## Rent step jumps (HRA)', '']
    if meta['rent_steps']:
        L += ['| Episode | Excess growth removed | Growth used instead | Median of |', '|---|---|---|---|']
        L += [f"| {x['from']} to {x['to']} | {x['excess_pct']}% | {x['replacement_mom_pct']}% a month | {x['median_of_months']} surrounding months |" for x in meta['rent_steps']]
    else:
        L.append('No step jumps detected.')
    cagr = lambda s: ((s.iloc[-1] / s.iloc[0]) ** (12 / (len(s) - 1)) - 1) * 100
    r0 = p.loc[MOSPI_START:]
    L += ['', f"Long-run rent growth {r0.index[0]:%b %Y} to {r0.index[-1]:%b %Y}: raw {cagr(r0.rent_idx_raw.dropna()):.2f}% a year, "
          f"with the HRA excess removed {cagr(r0.rent_idx.dropna()):.2f}% a year (CPI {cagr(r0.cpi.dropna()):.2f}%). "
          'Checked Jul 2021 and Jan 2024 (DA-linked HRA revisions): no visible step, not smoothed.']
    L += ['', f'![Rent before and after]({rel(paths["rent"])})', '',
          '## Chained CPI vs implied CPI', '',
          f'Annual-average inflation (each year\'s average index vs the previous year\'s). Flag = gap above {CPI_DIVERGENCE_PP} pp (a warning, not a failure). Accepted: the 2013 gap is a difference in the deflator BIS used; our chained MoSPI CPI is not adjusted toward it.', '',
          '| Year | Chained CPI | Implied | Gap (pp) | Flag |', '|---|---|---|---|---|']
    L += [f"| {y} | {r.cpi:.2f}% | {r.cpi_implied:.2f}% | {r.diff_pp:+.2f} | {'⚠️' if r.flag else ''} |" for y, r in cpi_divergence(p).iterrows()]
    L += ['', f'![CPI chained vs implied]({rel(paths["cpi"])})', '',
          '## Loan rate', '', f"Spread {meta['loan_rate']['spread']*100:.2f} pts ({meta['loan_rate']['spread_basis']}). "
          f"Before {meta['loan_rate']['approximation_before']} the series is an approximation.", '',
          f'![Loan rate vs repo]({rel(paths["loan"])})', '']
    REPORT.write_text('\n'.join(L), encoding='utf-8', newline='\n')
    return ok


def run(p, flags, meta):
    results = checks(p, flags)
    ok = report(p, flags, meta, results)
    for r in results:
        if not r[2]:
            print(f'FAIL {r[0]} [{r[1]}]: {r[3]}')
    return ok
