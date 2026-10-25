"""The committed panel must pass every data-quality rule (pipeline/transform/quality.py), and the
checks themselves must catch bad data. Run: python -m pytest tests"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pipeline.transform import quality

DATA = Path(__file__).resolve().parents[1] / 'data'


@pytest.fixture(scope='module')
def panel():
    return pd.read_csv(DATA / 'processed' / 'panel_monthly.csv', index_col=0, parse_dates=True)


def test_every_check_passes(panel):
    failed = [r for r in quality.checks(panel) if not r[2]]
    assert not failed, failed


def test_report_and_metadata_written(panel):
    assert 'ALL CHECKS PASSED' in (DATA / 'quality_report.md').read_text(encoding='utf-8')
    meta = json.loads((DATA / 'processed' / 'panel_metadata.json').read_text())
    assert set(meta['columns']) == set(panel.columns)
    assert meta['loan_rate']['approximation_before'] == '2019-10'
    assert any(x['series'] == 'liquid' and x['date'] == '2015-08-30' for x in meta['face_value_splices'])
    assert 'SPLICED' in meta['columns']['fund']


def test_loan_rate_is_repo_plus_spread_reset_quarterly(panel):
    q = panel['repo'].resample('QE').last().shift(1)
    expected = q.reindex(panel.index, method='bfill') + 0.025
    pd.testing.assert_series_equal(panel['loan_rate'], expected, check_names=False, atol=1e-9)


# ---- the checks catch bad data ----

def broken(panel, col, month, value):
    p = panel.copy()
    p.loc[month, col] = value
    return {(r[0], r[1]) for r in quality.checks(p) if not r[2]}


def test_gap_is_caught(panel):
    assert ('no gaps', 'cpi') in broken(panel, 'cpi', '2018-05-31', np.nan)


def test_bound_breach_is_caught(panel):
    assert ('monthly move in bounds', 'house_idx') in broken(panel, 'house_idx', '2015-05-31', panel.loc['2015-04-30', 'house_idx'] * 1.07)
    assert ('monthly move in bounds', 'liquid') in broken(panel, 'liquid', '2020-05-31', panel.loc['2020-04-30', 'liquid'] * 0.999)


def test_stale_series_is_caught(panel):
    p = panel.copy()
    p.loc['2026-07-31':, 'repo'] = np.nan
    assert ('fresh', 'repo') in {(r[0], r[1]) for r in quality.checks(p) if not r[2]}
