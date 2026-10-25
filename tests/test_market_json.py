"""web/data/market.json: valid against its schema, small, and faithful to the validated panel."""
import json
from pathlib import Path

import jsonschema
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
MARKET = ROOT / 'web' / 'data' / 'market.json'
SCHEMA = ROOT / 'web' / 'data' / 'market.schema.json'


@pytest.fixture(scope='module')
def doc():
    return json.loads(MARKET.read_text(encoding='utf-8'))


def validator():
    schema = json.loads(SCHEMA.read_text(encoding='utf-8'))
    jsonschema.Draft202012Validator.check_schema(schema)
    return jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())


def test_matches_schema(doc):
    errors = [f'{"/".join(map(str, e.absolute_path))}: {e.message}' for e in validator().iter_errors(doc)]
    assert not errors, errors[:10]


def test_schema_rejects_bad_documents(doc):
    v = validator()
    bad_flag = json.loads(json.dumps(doc)); bad_flag['meta']['series']['cpi']['flags'][0][0] = 'guess'
    bad_month = json.loads(json.dumps(doc)); bad_month['series']['fund']['start'] = '2006-13'
    missing = json.loads(json.dumps(doc)); del missing['stats']
    bad_time = json.loads(json.dumps(doc)); bad_time['meta']['generated_at'] = '26/10/2026 02:29'   # needs rfc3339-validator
    for d in (bad_flag, bad_month, missing, bad_time):
        assert not v.is_valid(d)


def test_under_300_kb():
    assert MARKET.stat().st_size < 300 * 1024


def test_series_equal_the_panel(doc):
    panel = pd.read_csv(ROOT / 'data' / 'processed' / 'panel_monthly.csv', index_col=0, parse_dates=True)
    flags = pd.read_csv(ROOT / 'data' / 'processed' / 'panel_flags.csv', index_col=0, parse_dates=True, dtype=str)
    assert set(doc['series']) == set(panel.columns)
    for c, s in doc['series'].items():
        p = panel[c].dropna()
        assert s['start'] == f'{p.index[0]:%Y-%m}' and len(s['values']) == len(p), c
        np.testing.assert_allclose(s['values'], p.values, rtol=1e-6, err_msg=c)
        months = sum((pd.Period(b) - pd.Period(a)).n + 1 for _, a, b in doc['meta']['series'][c]['flags'])
        assert months == flags[c].notna().sum(), c   # flag runs cover every value exactly once


def test_house_stats_use_quarterly_changes(doc):
    h = doc['stats']['series']['house_idx']
    assert h['frequency'] == 'quarterly' and 'QUARTERLY' in doc['stats']['method']
    assert 60 <= h['n'] <= 80          # ~4 a year since 2009, not ~12


def test_correlation_matrix_is_valid(doc):
    m = np.array(doc['stats']['correlation']['matrix'])
    assert m.shape == (len(doc['stats']['correlation']['names']),) * 2
    np.testing.assert_allclose(np.diag(m), 1)
    np.testing.assert_allclose(m, m.T)
    assert np.linalg.eigvalsh(m).min() > 0      # usable for Monte Carlo (Cholesky needs positive definite)
