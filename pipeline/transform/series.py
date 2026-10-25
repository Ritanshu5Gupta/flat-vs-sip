"""Building blocks that turn raw source series into clean month-end series. Pure functions, no I/O."""
import numpy as np
import pandas as pd


def month_end(s):
    """Last observation in each calendar month, indexed at month end. Empty months stay NaN."""
    return s.resample('ME').last()


def splice_face_value(s, name, log):
    """Undo NAV re-denominations: a one-day ratio above 5x or below 0.2x is a face-value change, not a
    return. Rescale all earlier history by that ratio so the series is continuous, and log it."""
    s = s.copy()
    r = s / s.shift(1)
    for d in r[(r > 5) | (r < 0.2)].index:
        f = float(r[d])
        s.loc[s.index < d] *= f
        log.append({'series': name, 'date': str(d.date()), 'factor': round(f, 4)})
    return s


def chain_daily(old, new, name, log):
    """Use `old` up to the first date of `new`, then `new` rescaled to match `old` on that date.
    Returns are therefore old's before the link and new's after it."""
    link = new.index[0]
    if link not in old.index:
        raise ValueError(f'{name}: {link.date()} missing from the older series, cannot link')
    f = float(old[link] / new[link])
    log.append({'series': name, 'link_date': str(link.date()), 'factor': round(f, 6)})
    return pd.concat([old[old.index <= link], new[new.index > link] * f])


def chain_monthly(pieces, name, log):
    """Chain-link monthly index pieces on growth. pieces = [(series, first month to use), ...].

    Each later piece takes over from its start month L. If the running series has a value at L, the
    piece is rescaled to match it there (so growth from L on is the piece's own). If L directly
    follows the running series' last month, the pieces are joined as they stand (only valid when
    they share a base; the caller says so by choosing L)."""
    s, first = pieces[0]
    out = s[s.index >= first]
    for p, start in pieces[1:]:
        p = p[p.index >= start]
        L = p.index[0]
        if L in out.index:
            f = float(out[L] / p[L])
            how = 'rescaled at overlap'
        elif L == out.index[-1] + pd.offsets.MonthEnd(1):
            f, how = 1.0, 'joined, same base'
        else:
            raise ValueError(f'{name}: no overlap or adjacency at {L.date()}')
        log.append({'series': name, 'link_month': str(L.date())[:7], 'factor': round(f, 6), 'how': how})
        out = pd.concat([out[out.index < L], p * f])
    return out


def quarterly_avg_to_monthly(q):
    """BIS/FRED quarterly values are averages over the quarter, and FRED dates them at quarter start
    (e.g. 2009-01-01 = Q1 2009 = Jan-Mar average). An average best represents the quarter's middle,
    so each value is placed at its mid-quarter month end (Q1 -> 28 Feb) and the months in between
    are filled by straight-line interpolation of the log, i.e. constant growth between quarters.
    No extrapolation: the monthly series runs from the first to the last mid-quarter month."""
    m = q.copy()
    m.index = m.index + pd.offsets.MonthEnd(2)   # quarter start + 1 month, at month end
    m = m.resample('ME').asfreq()
    return np.exp(np.log(m).interpolate())


def detect_steps(s, factors={1: 3.0, 3: 2.5}, window=24):
    """Months inside step jumps. For each horizon k, a step is a k-month log change larger than
    factors[k] x the median absolute k-month change over the previous `window` months. k=1 (3x) catches
    one-month jumps; k=3 (2.5x) catches a step phased in over a few months, like the 2017 HRA
    revision, which never exceeds 3x in any single month or 3-month window.
    Returns a sorted list of month ends, with all k months of each flagged change included.
    Shorter horizons run first; windows containing a month they already flagged are skipped, so a
    single jump isn't flagged again, with its neighbours, as a 3-month step."""
    mom = np.log(s).diff()
    months = set()
    for k, factor in sorted(factors.items()):
        c = mom.rolling(k).sum()                         # NaN for any window touching a flagged month
        med = c.abs().rolling(window, min_periods=window // 2).median().shift(k)
        for t in c[c.abs() > factor * med].index:
            i = s.index.get_loc(t)
            months.update(s.index[i - k + 1:i + 1])
        mom[sorted(months)] = np.nan
    return sorted(months)


def episodes(months):
    """Group month ends into runs of consecutive months."""
    runs = []
    for m in months:
        if runs and m == runs[-1][-1] + pd.offsets.MonthEnd(1):
            runs[-1].append(m)
        else:
            runs.append([m])
    return runs


def smooth_steps(s, steps, around=6):
    """Remove each step episode's excess growth: inside it, monthly growth is replaced by the median
    growth of the `around` months on each side (12 in all), skipping flagged months. Every other
    month keeps its own growth, so levels after an episode are lower than raw by the excess."""
    mom = np.log(s).diff()
    out = mom.copy()
    info = []
    flagged = set(steps)
    for ep in episodes(steps):
        i0, i1 = s.index.get_loc(ep[0]), s.index.get_loc(ep[-1])
        near = [m for m in list(s.index[max(1, i0 - around):i0]) + list(s.index[i1 + 1:i1 + 1 + around]) if m not in flagged]
        base = float(mom[near].median())
        excess = float((mom[ep] - base).sum())
        out[ep] = base
        info.append({'from': str(ep[0].date())[:7], 'to': str(ep[-1].date())[:7], 'excess_pct': round(excess * 100, 2),
                     'replacement_mom_pct': round(base * 100, 3), 'median_of_months': len(near)})
    return s.iloc[0] * np.exp(out.fillna(0).cumsum()), info


def extend_back(s, donor):
    """Extend `s` to earlier months using `donor`'s growth: s[t] = s[first] * donor[t] / donor[first]."""
    first = s.first_valid_index()
    early = donor[donor.index < first].dropna()
    return pd.concat([s[first] * early / donor[first], s.loc[first:]])


def loan_rate(repo_m, spread):
    """External-benchmark (EBLR) home-loan rate: the repo rate at the end of the previous quarter
    plus a fixed spread, reset each quarter. repo_m is month-end repo as a decimal."""
    q = repo_m.resample('QE').last().shift(1)          # value applying during each quarter
    return q.reindex(repo_m.index, method='bfill') + spread
