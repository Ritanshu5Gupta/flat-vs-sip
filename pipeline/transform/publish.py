"""Validated panel -> web/data/market.json, the only data file the web pages read.

Called by build.main() only after every quality check has passed. Layout (see web/data/market.schema.json):
  meta    provenance: when, which pipeline version and git commit, and per series its source, units,
          coverage and per-month quality flags as runs [flag, first month, last month]
  series  {name: {start: 'YYYY-MM', values: [...]}}: one value per month from start, no gaps
  stats   return statistics for the Monte Carlo page"""
import datetime as dt
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from pipeline import __version__
from pipeline.mc import estimate as mc_estimate

ROOT = Path(__file__).resolve().parents[2]
MARKET = ROOT / 'web' / 'data' / 'market.json'

SERIES = {   # name: (source, units)
    'fund': ('AMFI NAV via api.mfapi.in, schemes 100822 then 120716', 'NAV in ₹, growth option (returns include dividends, net of fund costs)'),
    'fund_reg': ('AMFI NAV via api.mfapi.in, scheme 100822', 'NAV in ₹, growth option'),
    'liquid': ('AMFI NAV via api.mfapi.in, scheme 100868', 'NAV in ₹, growth option (rescaled for the 2015 face-value change)'),
    'house_idx': ('BIS residential property prices via FRED QINN628BIS', 'index, 2010 = 100'),
    'house_real_idx': ('BIS residential property prices via FRED QINR628BIS', 'index, 2010 = 100, in constant prices'),
    'cpi': ('MoSPI CPI urban general (api.mospi.gov.in); BIS-implied before 2011', 'index, base-2012 scale'),
    'cpi_implied': ('FRED QINN628BIS / QINR628BIS x 100', 'index, 2010 = 100'),
    'rent_idx_raw': ('MoSPI CPI urban housing / actual rents (api.mospi.gov.in); cpi growth before 2011', 'index, base-2012 scale'),
    'rent_idx': ('rent_idx_raw with the 2017 HRA step excess removed', 'index, base-2012 scale'),
    'repo': ('RBI policy repo rate via BIS WS_CBPOL', 'decimal a year (0.055 = 5.5%)'),
    'loan_rate': ('repo + fixed spread, reset quarterly (EBLR rule)', 'decimal a year'),
}
# Monte Carlo inputs: (column, kind). 'log' = log change of a level, 'diff' = change in a rate.
STATS = [('fund', 'log'), ('liquid', 'log'), ('house_idx', 'log'), ('cpi', 'log'), ('rent_idx', 'log'), ('repo', 'diff')]
STATS_FLAGS = {'real', 'smoothed'}   # interpolated, proxy, fallback and approximation values are left out


def git_info():
    run = lambda *a: subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    # dirty = uncommitted changes to anything except the pipeline's own outputs
    return run('rev-parse', 'HEAD') or None, bool(run('status', '--porcelain', '--', '.', ':!data', ':!web/data/market.json', ':!pipeline/raw',
                                                   ':!docs/monte_carlo_design.md', ':!docs/mc_design_numbers.json'))


def runs(flags):
    """[[flag, first month, last month], ...] for consecutive months sharing a flag."""
    out = []
    for m, f in flags.dropna().items():
        ym = f'{m:%Y-%m}'
        if out and out[-1][0] == f:
            out[-1][2] = ym
        else:
            out.append([f, ym, ym])
    return out


def changes(s, kind):
    return np.log(s).diff() if kind == 'log' else s.diff()


def stats(p, flags):
    """Annualised mean and volatility of each series' own changes, and a correlation matrix on
    quarterly changes over the window they all share.

    House prices are BIS quarterly averages, so their statistics use the published quarterly values
    only (the mid-quarter months), never the interpolated months, which would understate volatility.
    For the correlations every series is put on that same footing: quarterly averages of its monthly
    values, then quarter-on-quarter changes."""
    out = {}
    q = {}
    for c, kind in STATS:
        keep = p[c].where(flags[c].isin(STATS_FLAGS))
        if c == 'house_idx':
            x, per_year, freq = changes(keep.dropna(), kind).dropna(), 4, 'quarterly'
            qs = keep.dropna()
        else:
            x, per_year, freq = changes(keep, kind).dropna(), 12, 'monthly'
            qs = keep.resample('QE').mean()[keep.resample('QE').count() == 3]
        qs.index = qs.index.to_period('Q')
        q[c] = changes(qs, kind)
        out[c] = {'change': 'log change' if kind == 'log' else 'change in rate', 'frequency': freq,
                  'from': f'{x.index[0]:%Y-%m}', 'to': f'{x.index[-1]:%Y-%m}', 'n': int(len(x)),
                  'mean_annual': round(float(x.mean() * per_year), 6), 'vol_annual': round(float(x.std() * np.sqrt(per_year)), 6)}
    qdf = pd.DataFrame(q).dropna()
    corr = qdf.corr()
    return {
        'method': 'Annualised from log changes (rates: changes in level). Monthly series x12 / x sqrt(12); house_idx '
                  'uses published QUARTERLY values only, x4 / x2. Only values flagged real or smoothed are used. '
                  'Correlations: quarter-on-quarter changes of quarterly averages, common window.',
        'series': out,
        'correlation': {'names': list(corr.columns), 'frequency': 'quarterly', 'from': str(qdf.index[0]), 'to': str(qdf.index[-1]),
                        'n': int(len(qdf)), 'matrix': corr.round(4).values.tolist()},
    }


def market_json(p, flags, meta, commit, dirty):
    series, smeta = {}, {}
    for c in p:
        s = p[c].dropna()
        series[c] = {'start': f'{s.index[0]:%Y-%m}', 'values': [float(f'{v:.7g}') for v in s.values]}
        smeta[c] = {'description': meta['columns'][c], 'source': SERIES[c][0], 'units': SERIES[c][1], 'frequency': 'monthly',
                    'first': f'{s.index[0]:%Y-%m}', 'last': f'{s.index[-1]:%Y-%m}', 'flags': runs(flags[c])}
    doc = {
        'meta': {'generated_at': dt.datetime.now().astimezone().isoformat(timespec='seconds'), 'pipeline_version': __version__,
                 'git_commit': commit, 'git_dirty': dirty, 'panel_end': meta['panel_end'][:7],
                 'flag_meaning': meta['flags']['meaning'], 'loan_rate': meta['loan_rate'], 'series': smeta},
        'series': series,
        'stats': stats(p, flags),
    }
    doc['mc'] = mc_estimate.build(doc)   # pools from the same rounded values the pages read
    return doc


def write(p, flags, meta, commit, dirty):
    MARKET.parent.mkdir(parents=True, exist_ok=True)
    doc = market_json(p, flags, meta, commit, dirty)
    MARKET.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8', newline='\n')
    return MARKET.stat().st_size
