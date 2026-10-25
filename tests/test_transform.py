"""Unit tests for pipeline/transform/series.py on small synthetic series."""
import numpy as np
import pandas as pd
import pytest

from pipeline.transform import series as S


def months(start, values):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq='ME'), dtype=float)


def test_face_value_splice_rescales_history():
    s = pd.Series([10.0, 10.1, 1011.0, 1012.0], index=pd.date_range('2015-08-28', periods=4, freq='D'))
    log = []
    out = S.splice_face_value(s, 'liquid', log)
    assert log == [{'series': 'liquid', 'date': '2015-08-30', 'factor': 100.099}]
    assert out.iloc[-1] == 1012.0 and out.iloc[1] == pytest.approx(1011.0)


def test_chain_daily_keeps_old_returns_then_new():
    old = pd.Series([100.0, 110.0, 121.0], index=pd.date_range('2013-01-01', periods=3, freq='D'))
    new = pd.Series([50.0, 60.0], index=old.index[1:])
    log = []
    out = S.chain_daily(old, new, 'fund', log)
    assert list(out) == [100.0, 110.0, 132.0] and log[0]['factor'] == 2.2


def test_chain_monthly_rescales_at_overlap_and_joins_adjacent():
    a = months('2011-01', [100, 101, 102])
    b = months('2011-04', [102.5, 103.5])                 # adjacent, same base: joined as is
    c = months('2011-05', [50, 51])                        # overlaps May: rescaled to 103.5 there
    log = []
    out = S.chain_monthly([(a, a.index[0]), (b, b.index[0]), (c, c.index[0])], 'x', log)
    assert list(out.round(4)) == [100, 101, 102, 102.5, 103.5, 105.57]
    assert [x['how'] for x in log] == ['joined, same base', 'rescaled at overlap']
    with pytest.raises(ValueError, match='no overlap'):
        S.chain_monthly([(a, a.index[0]), (months('2011-09', [1, 2]), '2011-09')], 'x', [])


def test_quarterly_averages_sit_mid_quarter_and_grow_geometrically():
    q = pd.Series([100.0, 121.0], index=pd.to_datetime(['2009-01-01', '2009-04-01']))
    m = S.quarterly_avg_to_monthly(q)
    assert [d.strftime('%Y-%m-%d') for d in m.index] == ['2009-02-28', '2009-03-31', '2009-04-30', '2009-05-31']
    assert list(m.round(4)) == [100.0, 106.5602, 113.5508, 121.0]   # 1.21 ** (1/3) a month


def test_detect_steps_one_month_jump_and_phased_step():
    rng = np.random.default_rng(0)
    g = 0.004 + rng.normal(0, 0.001, 60)
    jump = g.copy(); jump[40] = 0.05
    assert S.detect_steps(months('2011-01', 100 * np.exp(np.cumsum(jump)))) == [months('2011-01', jump).index[40]]
    phased = g.copy(); phased[40:44] += 0.006      # four months at ~2.5x normal growth, none alone 3x
    flagged = S.detect_steps(months('2011-01', 100 * np.exp(np.cumsum(phased))))
    assert flagged and all(months('2011-01', g).index[38] <= d <= months('2011-01', g).index[44] for d in flagged)


def test_smooth_steps_removes_the_excess_only():
    g = np.full(48, 0.004); g[24:30] = 0.006; g[30:33] = 0.02     # 6 months before: 0.4%, 6 after: 0.6%
    g[33:39] = 0.006
    s = months('2011-01', 100 * np.exp(np.cumsum(g)))
    out, info = S.smooth_steps(s, list(s.index[30:33]))
    assert out.iloc[:30].values == pytest.approx(s.iloc[:30].values)          # before: untouched
    assert np.log(out).diff().iloc[30:33].values == pytest.approx(0.006)        # median of the 12 neighbours
    assert out.iloc[-1] / s.iloc[-1] == pytest.approx(np.exp(-3 * 0.014))      # excess removed for good
    assert info[0]['excess_pct'] == pytest.approx(4.2) and info[0]['median_of_months'] == 12


def test_extend_back_uses_donor_growth():
    s = months('2011-01', [100.0, 101.0])
    donor = months('2010-11', [50.0, 55.0, 60.0, 61.0])
    out = S.extend_back(s, donor)
    assert list(out.round(4)) == [83.3333, 91.6667, 100.0, 101.0]


def test_loan_rate_resets_on_previous_quarter_end_repo():
    repo = months('2019-01', [0.065] * 3 + [0.06] * 3 + [0.0575] * 3)
    lr = S.loan_rate(repo, 0.025)
    assert lr.isna().iloc[:3].all()
    assert list(lr.iloc[3:].round(6)) == [0.09] * 3 + [0.085] * 3
