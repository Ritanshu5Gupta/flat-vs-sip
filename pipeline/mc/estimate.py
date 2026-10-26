"""Monte Carlo inputs (docs/monte_carlo_design.md): bootstrap pools and the data statistics the design cites.

Built from the exact rounded values published in market.json, so the simulator's historical-replay
mode sees the same numbers as the backtest. Quarterly 'blocks' are the 3 months ending at each BIS
mid-quarter month (Feb/May/Aug/Nov): the house change Feb->May belongs to the block Mar-May, which is
also how the panel's log-interpolated monthly house series spreads it."""
import numpy as np
import pandas as pd

ALPHA_STEP, ALPHA_MAX = 0.02, 0.6
BLOCK_E, BLOCK_S = 6, 12                  # expected block lengths (months, quarters), design §3 / §3a
REPO_BOUNDS = [0.035, 0.095]              # design §7, approved
WINDOW60_FIRST = '2011-05'                # first block of real (not proxy/fallback) rent and CPI: Mar-May 2011


def series_of(market, name):
    s = market['series'][name]
    return pd.Series(s['values'], index=pd.period_range(s['start'], periods=len(s['values']), freq='M'))


def flags_of(market, name):
    f = pd.Series(index=series_of(market, name).index, dtype=object)
    for flag, a, b in market['meta']['series'][name]['flags']:
        f[pd.Period(a, 'M'):pd.Period(b, 'M')] = flag
    return f


def logdiff(s):
    return np.log(s).diff().dropna()


def ar_fit(x, p):
    """OLS AR(p) without constant on a demeaned series: (coefs, centred residuals, AIC)."""
    X = np.column_stack([x[p - j - 1:len(x) - j - 1] for j in range(p)]); y = x[p:]
    phi, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ phi
    return phi, e - e.mean(), len(y) * np.log(e @ e / len(y)) + 2 * p


def ar_sieve(x):
    """Sensitivity only (design §3a): the AIC-chosen AR(p), p <= 4, and AR(4) for comparison."""
    fits = {p: ar_fit(x, p) for p in range(1, 5)}
    aic = min(fits, key=lambda p: fits[p][2])
    pack = lambda p: {'p': p, 'phi': [round(float(v), 8) for v in fits[p][0]], 'resid': [round(float(v), 10) for v in fits[p][1]]}
    return {'aic': pack(aic), 'ar4': pack(4)}


def build(market):
    fund, house, rent, cpi, repo = (series_of(market, n) for n in ('fund', 'house_idx', 'rent_idx', 'cpi', 'repo'))
    hflags = flags_of(market, 'house_idx')

    pool_e = logdiff(fund)                                               # monthly, May 2006 -> latest
    hq = house[hflags == 'real']                                         # published mid-quarter points
    house_obs = logdiff(hq)                                              # change ending at each mid-quarter month
    alpha = float(house_obs.autocorr(1)); alpha_se = 1 / np.sqrt(len(house_obs))

    seasonal = {}
    blocks = house_obs.index[1:]                                         # first change is lost to de-smoothing
    cols = {}
    for name, s in (('rent', rent), ('cpi', cpi)):
        x = logdiff(s)
        real = x[flags_of(market, 'rent_idx' if name == 'rent' else 'cpi').reindex(x.index).isin(['real', 'smoothed'])]
        mu = real.groupby(real.index.month).mean(); adj = mu - mu.mean()
        seasonal[name] = [float(adj[m]) for m in range(1, 13)]
        d = x - x.index.month.map(adj).values
        cols[name] = [float(d[b - 2:b].sum()) for b in blocks]          # the 3 months ending at block month b
        assert all(len(d[b - 2:b]) == 3 for b in blocks), f'{name}: incomplete block'
    drepo = repo.diff().dropna()
    cols['drepo'] = [[float(v) for v in drepo[b - 2:b]] for b in blocks]

    star = (house_obs - alpha * house_obs.shift(1)).dropna() / (1 - alpha)
    return {
        'pool_e': {'start': str(pool_e.index[0]), 'x': [float(v) for v in pool_e.values]},
        'house_obs': {'start': str(house_obs.index[0]), 'x': [float(v) for v in house_obs.values]},
        'pool_s': {'first_block': str(blocks[0]), 'rent': cols['rent'], 'cpi': cols['cpi'], 'drepo': cols['drepo'],
                   'window60_offset': int(list(blocks).index(pd.Period(WINDOW60_FIRST, 'M')))},
        'alpha': {'hat': round(alpha, 6), 'se': round(alpha_se, 6), 'step': ALPHA_STEP, 'max': ALPHA_MAX},
        'blocks': {'equity_months': BLOCK_E, 'slow_quarters': BLOCK_S},
        'repo': {'latest': market['meta']['loan_rate']['latest_repo'], 'bounds': REPO_BOUNDS},
        'seasonal': seasonal,
        'ar_sieve': ar_sieve((star - star.mean()).values),
    }


def stats(market):
    """Data statistics cited in the design doc (§1, §4). Rounded as displayed."""
    mc = build(market)
    e = pd.Series(mc['pool_e']['x']); h = pd.Series(mc['house_obs']['x']); a = mc['alpha']['hat']
    star = ((h - a * h.shift(1)) / (1 - a)).dropna()
    ac = lambda x, k: float(pd.Series(x).autocorr(k))
    vr = lambda x, k: float(np.convolve(x - x.mean(), np.ones(k), 'valid').var() / (k * (x - x.mean()).var()))
    fund = series_of(market, 'fund')
    e.index = pd.period_range(mc['pool_e']['start'], periods=len(e), freq='M')
    return {
        'eq_n': len(e), 'eq_mean': e.mean() * 12, 'eq_vol': e.std() * np.sqrt(12), 'eq_mean_se': e.std() * np.sqrt(12) / np.sqrt(len(e) / 12),
        'eq_skew': e.skew(), 'eq_kurt': e.kurt(), 'eq_worst': e.min(), 'eq_ac1': ac(e, 1), 'eq_ac1_sq': ac(e ** 2, 1),
        'eq_maxdd': float((fund / fund.cummax() - 1).min()), 'eq_crash_share': float((e[(e.index.year >= 2008) & (e.index.year <= 2009)] ** 2).sum() / (e ** 2).sum()),
        'h_n': len(h), 'h_mean': h.mean() * 4, 'h_vol': h.std() * 2, 'h_ac': [ac(h, k) for k in range(1, 5)], 'h_falls': int((h < 0).sum()),
        'h_worst': h.min(), 'alpha': a, 'alpha_se': mc['alpha']['se'],
        'hs_vol': star.std() * 2, 'hs_ac': [ac(star, k) for k in range(1, 5)], 'hs_falls': int((star < 0).sum()), 'hs_worst': star.min(),
        'h_vr': [vr(h.values, k) for k in (4, 8, 16)], 'hs_vr': [vr(star.values, k) for k in (4, 8, 16)], 'hs_n': len(star),
        'ar_aic_p': mc['ar_sieve']['aic']['p'], 'ar_aic_phi': mc['ar_sieve']['aic']['phi'], 'ar4_phi': mc['ar_sieve']['ar4']['phi'],
        'eq_lb6': ljung_box(e.values ** 2, 6),
        'h_annual_vol': float(logdiff(hq_feb(market)).std()),
        **rent_cpi_stats(market), **repo_stats(market), **block_correlations(market, mc, star),
    }


def ljung_box(x, lags):
    x = np.asarray(x) - np.mean(x); n = len(x); d = (x * x).sum()
    return float(n * (n + 2) * sum((x[k:] @ x[:-k] / d) ** 2 / (n - k) for k in range(1, lags + 1)))


def hq_feb(market):
    h = series_of(market, 'house_idx'); return h[h.index.month == 2]


def rent_cpi_stats(market):
    out = {}
    yoy = {}
    for name, col in (('rent', 'rent_idx'), ('cpi', 'cpi')):
        s = series_of(market, col); f = flags_of(market, col)
        s = s[f.isin(['real', 'smoothed'])]; x = logdiff(s)
        mu = x.groupby(x.index.month).transform('mean'); resid = x - mu
        out[f'{name}_n'] = len(x); out[f'{name}_mean'] = float(x.mean() * 12)
        out[f'{name}_vol'] = float(x.std() * np.sqrt(12)); out[f'{name}_vol_des'] = float(resid.std() * np.sqrt(12))
        out[f'{name}_r2_month'] = float(1 - resid.var() / x.var())
        y = (s / s.shift(12) - 1).dropna(); yoy[name] = y
        out[f'{name}_yoy_ac12'] = float(y.autocorr(12))
    out['rent_cpi_yoy_corr'] = float(yoy['rent'].corr(yoy['cpi']))
    q = {n: logdiff(series_of(market, c)['2011-01':].groupby(lambda p: p.asfreq('Q')).mean()) for n, c in (('rent', 'rent_idx'), ('cpi', 'cpi'))}
    b = np.polyfit(q['cpi'].values, q['rent'].values, 1); res = q['rent'].values - np.polyval(b, q['cpi'].values)
    out['rent_on_cpi_slope'] = float(b[0]); out['rent_on_cpi_r2'] = float(1 - res.var() / q['rent'].values.var())
    return out


def repo_stats(market):
    r = series_of(market, 'repo'); qe = r[r.index.month % 3 == 0]; d = qe.diff().dropna()
    return {'repo_n': len(d), 'repo_zero_share': float((d.abs() < 1e-9).mean()), 'repo_ac1': float(d.autocorr(1)),
            'repo_min': float(r.min()), 'repo_max': float(r.max()), 'repo_vol': float(d.std() * 2)}


def block_correlations(market, mc, star):
    """Equity vs house on the same 3-month blocks (ending at mid-quarter months), and house vs repo change."""
    e = pd.Series(mc['pool_e']['x'], index=pd.period_range(mc['pool_e']['start'], periods=len(mc['pool_e']['x']), freq='M'))
    blocks = [pd.Period(mc['pool_s']['first_block'], 'M') + 3 * k for k in range(len(mc['pool_s']['rent']))]
    eqb = [float(e[b - 2:b].sum()) for b in blocks]
    dr = [sum(x) for x in mc['pool_s']['drepo']]
    hob = mc['house_obs']['x'][1:]                                       # observed change in each block
    c = lambda a, b: float(np.corrcoef(a, b)[0, 1])
    return {'corr_n': len(blocks), 'corr_eq_house': c(eqb, hob), 'corr_eq_house_star': c(eqb, star.values),
            'corr_eq_repo': c(eqb, dr), 'corr_house_star_repo': c(star.values, dr)}
