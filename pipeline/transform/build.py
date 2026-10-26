"""Raw downloads -> data/processed/panel_monthly.csv (+ panel_metadata.json), then quality checks.

Run: python -m pipeline.transform   (uses whatever pipeline/raw/manifest.json points at; no network)"""
import datetime as dt
import hashlib
import json
from pathlib import Path

import pandas as pd

from pipeline.extract import fred, mfapi, mospi, repo_rate
from pipeline.extract.common import RAW
from pipeline.transform import series as S

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'data' / 'processed'
CALC_LOAN_RATE = 0.08            # calculator default (web/index.html DEFAULTS.loanRate)
LOAN_SPREAD = None               # None = CALC_LOAN_RATE minus the latest repo; set a number to override
EBLR_START = '2019-10'           # home loans repo-linked from 1 Oct 2019; earlier loan_rate is an approximation
MOSPI_START = '2011-01'          # before this, cpi falls back to the BIS-implied deflator and rent uses cpi growth as a proxy
FLAGS = ('real', 'interpolated', 'approximation', 'proxy', 'fallback', 'smoothed')


def load(source):
    """Parse a raw file listed in the manifest, after checking it still matches its recorded checksum."""
    e = json.loads((RAW / 'manifest.json').read_text())[source]
    body = (RAW / e['file']).read_bytes()
    if hashlib.sha256(body).hexdigest() != e['sha256']:
        raise ValueError(f"{source}: {e['file']} does not match its manifest checksum")
    if source.startswith('fred_'):
        return fred.parse(body, source[5:])
    if source.startswith('mfapi_'):
        return mfapi.parse(body, int(source[6:]))
    if source.startswith('mospi_'):
        return mospi.parse(body, mospi.SERIES[source][1])
    return repo_rate.parse(body)


def mospi_pieces(kind_2012, kind_2024):
    """[(series, first month), ...] for chain_monthly. Back runs to May 2013 and joins Current from
    June 2013 on the same base: Current's own Jan-May 2013 values sit ~6% (housing) / ~3% (general)
    below both Back and Current-from-June, so using them would put a false jump into June 2013.
    Base 2024 takes over from its first month, rescaled at that overlap month."""
    me = lambda s: s.set_axis(s.index + pd.offsets.MonthEnd(0))
    back = me(load(f'mospi_cpi2012back_urban_{kind_2012}'))
    cur = me(load(f'mospi_cpi2012_urban_{kind_2012}'))
    new = me(pd.concat([load(n) for n in sorted(mospi.SERIES) if n.startswith(f'mospi_cpi2024_urban_{kind_2024}_')]))
    return [(back, '2011-01'), (cur, '2013-06'), (new, new.index[0])]


def build():
    log = {'face_value_splices': [], 'links': [], 'rent_steps': []}
    end = pd.Timestamp.today().to_period('M').to_timestamp() - pd.Timedelta(days=1)   # last complete month

    # Equity fund: regular plan, then direct plan from its first NAV (2 Jan 2013)
    reg = S.splice_face_value(load('mfapi_100822'), 'fund_reg', log['face_value_splices'])
    dirp = S.splice_face_value(load('mfapi_120716'), 'fund_dir', log['face_value_splices'])
    fund = S.chain_daily(reg, dirp, 'fund (regular -> direct)', log['links'])
    liquid = S.splice_face_value(load('mfapi_100868'), 'liquid', log['face_value_splices'])

    house_n = S.quarterly_avg_to_monthly(load('fred_QINN628BIS'))
    house_r = S.quarterly_avg_to_monthly(load('fred_QINR628BIS'))

    cpi_implied = house_n / house_r * 100
    cpi = S.extend_back(S.chain_monthly(mospi_pieces('general', 'general'), 'cpi', log['links']), cpi_implied)
    rent_mospi = S.chain_monthly(mospi_pieces('housing', 'rent'), 'rent_idx', log['links'])
    steps = S.detect_steps(rent_mospi)
    rent_smooth, log['rent_steps'] = S.smooth_steps(rent_mospi, steps)
    rent_raw, rent = S.extend_back(rent_mospi, cpi), S.extend_back(rent_smooth, cpi)

    repo_d = load('bis_repo_rate_india')
    repo = S.month_end(repo_d)
    spread = LOAN_SPREAD if LOAN_SPREAD is not None else CALC_LOAN_RATE - float(repo_d.iloc[-1])

    p = pd.DataFrame({
        'fund': S.month_end(fund), 'fund_reg': S.month_end(reg), 'liquid': S.month_end(liquid),
        'house_idx': house_n, 'house_real_idx': house_r, 'cpi': cpi, 'cpi_implied': cpi_implied,
        'rent_idx_raw': rent_raw, 'rent_idx': rent, 'repo': repo, 'loan_rate': S.loan_rate(repo, spread),
    })
    p = p[(p.index >= '2001-04-30') & (p.index <= end)]
    p.index.name = 'month'

    # per-month quality flag for every value: what kind of number it is
    f = p.notna().replace({True: 'real', False: None}).astype(object)
    for c in ('house_idx', 'house_real_idx', 'cpi_implied'):   # only mid-quarter months hold a published value
        f.loc[p[c].notna() & ~p.index.month.isin([2, 5, 8, 11]), c] = 'interpolated'
    early = p.index < MOSPI_START
    f.loc[early & p['cpi'].notna(), 'cpi'] = 'fallback'
    for c in ('rent_idx_raw', 'rent_idx'):
        f.loc[early & p[c].notna(), c] = 'proxy'
    f.loc[steps, 'rent_idx'] = 'smoothed'
    f.loc[(p.index < EBLR_START) & p['loan_rate'].notna(), 'loan_rate'] = 'approximation'

    meta = {
        'generated_at': dt.datetime.now().astimezone().isoformat(timespec='seconds'),
        'panel_end': str(end.date()),
        'columns': {
            'fund': 'UTI Nifty 50 Index Fund NAV (growth): regular plan (100822) to 2 Jan 2013, then direct plan (120716) chain-linked. SPLICED: regular before 2013, direct after.',
            'fund_reg': 'UTI Nifty 50 Index Fund, regular plan (100822) throughout. Alternative to fund.',
            'liquid': 'HDFC Liquid Fund, regular growth (100868), face-value change spliced.',
            'house_idx': 'BIS residential property prices, India, nominal (FRED QINN628BIS), 2010=100. Quarterly averages placed at mid-quarter month, log-interpolated monthly.',
            'house_real_idx': 'As house_idx, real (FRED QINR628BIS).',
            'cpi': f'MoSPI CPI urban general, chained on growth: base 2012 Back (2011 to May 2013), Current (from Jun 2013), base 2024 (from Jan 2025). Base-2012 scale. FALLBACK before {MOSPI_START}: cpi_implied growth.',
            'cpi_implied': 'house_idx / house_real_idx x 100: the deflator BIS used. Cross-check only.',
            'rent_idx_raw': f"MoSPI CPI urban housing (base 2012), then base-2024 group 04.1 'Actual rental payments', chained like cpi. PROXY before {MOSPI_START}: cpi growth.",
            'rent_idx': 'rent_idx_raw with the excess growth of pay-commission HRA step(s) removed (see rent_steps).',
            'repo': 'RBI policy repo rate, last value of each month, decimal (BIS WS_CBPOL D.IN).',
            'loan_rate': f'repo at end of previous quarter + {spread:.4f} spread, reset quarterly. APPROXIMATION before {EBLR_START} (loans were not repo-linked).',
        },
        'flags': {'values': list(FLAGS), 'file': 'panel_flags.csv',
                  'meaning': {'real': 'published value (or a direct transform of one)', 'interpolated': 'between two published quarterly values',
                              'approximation': 'model of a rate that did not exist yet', 'proxy': 'another series stands in for this one',
                              'fallback': 'second-choice source for this series', 'smoothed': 'adjusted to remove a step jump'}},
        'loan_rate': {'spread': round(spread, 6), 'latest_repo': float(repo_d.iloc[-1]), 'spread_basis': f'calculator loan rate {CALC_LOAN_RATE} minus latest repo {float(repo_d.iloc[-1])} on {repo_d.index[-1].date()}'
                      if LOAN_SPREAD is None else 'set by LOAN_SPREAD', 'approximation_before': EBLR_START},
        **log,
        'sources': json.loads((RAW / 'manifest.json').read_text()),
    }
    return p, f, meta


def main():
    from pipeline.transform import publish, quality
    commit, dirty = publish.git_info()   # before we write anything, so our own outputs don't count as changes
    p, flags, meta = build()
    OUT.mkdir(parents=True, exist_ok=True)
    p.to_csv(OUT / 'panel_monthly.csv', float_format='%.6f', lineterminator='\n')
    flags.to_csv(OUT / 'panel_flags.csv', lineterminator='\n')
    (OUT / 'panel_metadata.json').write_text(json.dumps(meta, indent=1) + '\n', newline='\n')
    ok = quality.run(p, flags, meta)
    print(f"panel {p.index[0].date()} to {p.index[-1].date()}, {len(p)} months -> {OUT / 'panel_monthly.csv'}")
    if not ok:
        raise SystemExit('Data quality checks FAILED; see data/quality_report.md. web/data/market.json NOT updated.')
    size = publish.write(p, flags, meta, commit, dirty)
    print(f'market.json {size / 1024:.1f} KB -> {publish.MARKET}')


if __name__ == '__main__':
    main()
