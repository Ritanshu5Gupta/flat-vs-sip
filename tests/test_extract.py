"""Offline tests for the extract layer: parsers run on trimmed real responses in tests/fixtures/,
and fetch() runs against a fake network. Run: python -m pytest tests"""
import hashlib
import json
import urllib.error
from pathlib import Path

import pytest

from pipeline.extract import common, fred, mfapi, mospi, repo_rate

FIX = Path(__file__).parent / 'fixtures'
read = lambda name: (FIX / name).read_bytes()


# ---- parsers ----

def test_fred():
    s = fred.parse(read('fred_QINN628BIS.csv'), 'QINN628BIS')
    assert list(s.index.strftime('%Y-%m-%d')) == ['2009-01-01', '2009-04-01', '2009-07-01', '2026-01-01']
    assert s.iloc[0] == 78.5736 and s.iloc[-1] == 366.8395


def test_fred_rejects_renamed_header():
    with pytest.raises(ValueError, match='unexpected columns'):
        fred.parse(read('fred_QINN628BIS.csv').replace(b'observation_date', b'DATE'), 'QINN628BIS')


def test_mfapi_sorts_oldest_first():
    s = mfapi.parse(read('mfapi_120716.json'), 120716)
    assert list(s.index.strftime('%Y-%m-%d')) == ['2013-01-02', '2026-10-22', '2026-10-23']
    assert s.iloc[0] == 37.404 and s.iloc[-1] == 159.177


def test_mfapi_rejects_wrong_scheme():
    with pytest.raises(ValueError, match='scheme'):
        mfapi.parse(read('mfapi_120716.json'), 100822)


def test_mospi_2012():
    s = mospi.parse(read('mospi_cpi2012back_urban_housing.json'), ('subgroup', 'Housing-Overall'))
    assert list(s.index.strftime('%Y-%m')) == ['2013-03', '2013-04', '2013-05']
    assert list(s) == [106.2, 106.3, 106.7]


def test_mospi_2024_keeps_only_the_rent_group_row():
    s = mospi.parse(read('mospi_cpi2024_urban_rent.json'), ('code', '04.1'))
    assert list(s.index.strftime('%Y-%m')) == ['2026-08', '2026-09'] and list(s) == [103.78, 104.0]


def test_mospi_fails_on_multiple_pages():
    d = json.loads(read('mospi_cpi2024_urban_rent.json'))
    d['meta_data']['totalPages'] = 2
    with pytest.raises(ValueError, match='2 pages'):
        mospi.parse(json.dumps(d).encode(), ('code', '04.1'))


def test_mospi_fails_on_empty():
    with pytest.raises(ValueError, match='No Data Found'):
        mospi.parse(b'{"data":[],"msg":"No Data Found","statusCode":true}', ('code', '04.1'))


def test_repo_rate_drops_weekends_and_is_decimal():
    s = repo_rate.parse(read('bis_repo_rate_india.csv'))
    assert len(s) == 6 and '2026-10-17' not in s.index.strftime('%Y-%m-%d')
    assert s.iloc[-1] == 0.055


# ---- fetch: cache, manifest, failures ----

@pytest.fixture
def raw(tmp_path, monkeypatch):
    monkeypatch.setattr(common, 'RAW', tmp_path)
    monkeypatch.setattr(common, 'BACKOFF', (0, 0))
    return tmp_path


def test_fetch_caches_and_writes_manifest(raw, monkeypatch):
    calls = []
    monkeypatch.setattr(common, '_download', lambda url, legacy_tls=False: calls.append(url) or read('fred_QINN628BIS.csv'))
    parse = lambda b: fred.parse(b, 'QINN628BIS')
    common.fetch('fred_x', 'http://example/x', 'csv', parse, today='2026-01-31')
    first = json.loads((raw / 'manifest.json').read_text())
    common.fetch('fred_x', 'http://example/x', 'csv', parse, today='2026-01-31')
    assert len(calls) == 1, 'second run on the same day must reuse the cache'
    assert json.loads((raw / 'manifest.json').read_text()) == first
    e = first['fred_x']
    assert (raw / 'fred_x' / '2026-01-31.csv').read_bytes() == read('fred_QINN628BIS.csv')
    assert (e['rows'], e['first'], e['last']) == (4, '2009-01-01', '2026-01-01')
    assert e['sha256'] == hashlib.sha256(read('fred_QINN628BIS.csv')).hexdigest()
    common.fetch('fred_x', 'http://example/x', 'csv', parse, today='2026-02-01')
    assert len(calls) == 2, 'a new day downloads again'


def test_fetch_keeps_unparseable_response_out_of_cache(raw, monkeypatch):
    monkeypatch.setattr(common, '_download', lambda url, legacy_tls=False: b'<html>maintenance</html>')
    with pytest.raises(common.ExtractError, match='could not parse'):
        common.fetch('fred_x', 'http://example/x', 'csv', lambda b: fred.parse(b, 'QINN628BIS'), today='2026-01-31')
    assert not (raw / 'fred_x' / '2026-01-31.csv').exists()
    assert (raw / 'fred_x' / '2026-01-31.csv.bad').exists()


def test_download_retries_then_fails_loudly(raw, monkeypatch):
    attempts = []
    def boom(*a, **k):
        attempts.append(1)
        raise urllib.error.URLError('connection reset')
    monkeypatch.setattr(common.urllib.request, 'urlopen', boom)
    with pytest.raises(common.ExtractError, match='failed after 3 attempts'):
        common._download('http://example/x')
    assert len(attempts) == 3


def test_download_does_not_retry_client_errors(raw, monkeypatch):
    attempts = []
    def bad_request(*a, **k):
        attempts.append(1)
        raise urllib.error.HTTPError('http://example/x', 400, 'Bad Request', {}, None)
    monkeypatch.setattr(common.urllib.request, 'urlopen', bad_request)
    with pytest.raises(common.ExtractError, match='HTTP 400'):
        common._download('http://example/x')
    assert len(attempts) == 1
