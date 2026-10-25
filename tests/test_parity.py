"""Parity: the research port (pipeline/sim.py) must agree with the canonical engine (web/model_core.js)
to the rupee on final A and B, after sale and tax, both on smooth inputs and on real historical paths
from web/data/market.json. Also runs the Node tests (calculator goldens, backtest reproduction), so
`python -m pytest tests` is the one command for everything."""
import json
import subprocess
from pathlib import Path

import pytest

from pipeline.sim import BASE, simulate

ROOT = Path(__file__).resolve().parents[1]
MARKET = json.loads((ROOT / 'web' / 'data' / 'market.json').read_text(encoding='utf-8'))

CASES = {
    'base case (20y)': {},
    'old regime + 80C': {'regime': 'old', 'claim80C': True},
    'horizon 5': {'horizon': 5},
    'horizon 12': {'horizon': 12},
    'horizon 30 (loan ends at 20)': {'horizon': 30},
    'tenure 25 > horizon 12': {'tenure': 25, 'horizon': 12},
    'old + 80C, 12y horizon, 15y loan': {'regime': 'old', 'claim80C': True, 'horizon': 12, 'tenure': 15},
    'cautious market': {'equityRet': 0.10, 'appreciation': 0.06},
    'property boom': {'appreciation': 0.10, 'rentEsc': 0.08},
    'spreadsheet preset': {'rentEsc': 0.10, 'renterFurn': 0, 'insurance': 0},
    'Sec 54 + high rent (A invests surplus)': {'sec54': True, 'rent': 60000, 'horizon': 25},
    'no loan (100% down)': {'dpPct': 1},
    'zero loan rate': {'loanRate': 0},
    'partial final year (7.5y)': {'horizon': 7.5},
}


def month(s):
    return int(s[:4]) * 12 + int(s[5:7]) - 1


def growth(name, start, N):
    s = MARKET['series'][name]
    v = s['values'][month(start) - month(s['start']):][:N + 1]
    assert len(v) == N + 1, f'{name} does not cover {start} + {N} months'
    return [v[i] / v[i - 1] - 1 for i in range(1, N + 1)]


def levels(name, start, N):
    s = MARKET['series'][name]
    return s['values'][month(start) - month(s['start']) + 1:][:N]


# (start month, horizon years, extra inputs, loan options): real windows from market.json
WINDOWS = {
    'Feb 2009, 10y (pre-2011 proxy/fallback, rising rates)': ('2009-02', 10, {}, {}),
    'Jan 2011, 15y': ('2011-01', 15, {}, {}),
    'Jun 2013, 12y, old regime + 80C': ('2013-06', 12, {'regime': 'old', 'claim80C': True, 'tenure': 15}, {}),
    'Feb 2016, 10y': ('2016-02', 10, {}, {}),
    'Oct 2019, 6y (EBLR era, 2020 cuts)': ('2019-10', 6, {}, {}),
    'Feb 2009, 10y, EMI recomputed': ('2009-02', 10, {}, {'reset': 'emi'}),
    'Feb 2009, 17y, 25y loan, 26y cap': ('2009-02', 17, {'tenure': 25}, {'maxTenureYears': 26}),
}


def window_case(start, horizon, extra, loan):
    N = horizon * 12
    paths = {'house': growth('house_idx', start, N), 'fund': growth('fund', start, N), 'rent': growth('rent_idx', start, N),
             'cpi': growth('cpi', start, N), 'loanRate': levels('loan_rate', start, N)}
    return {'p': dict(BASE, horizon=horizon, **extra), 'paths': paths, **loan}


def run_js(cases):
    out = subprocess.run(['node', str(ROOT / 'tests' / 'parity_runner.js')], input=json.dumps(cases),
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


@pytest.fixture(scope='module')
def js():
    return dict(zip(CASES, run_js([{'p': dict(BASE, **c)} for c in CASES.values()])))


@pytest.fixture(scope='module')
def js_paths():
    return dict(zip(WINDOWS, run_js([window_case(*w) for w in WINDOWS.values()])))


@pytest.mark.parametrize('name', CASES)
def test_python_matches_js_to_the_rupee(js, name):
    py = simulate(dict(BASE, **CASES[name]))
    for k in ('aNet', 'bNet'):
        assert abs(py[k] - js[name][k]) < 1, f"{name} {k}: sim.py {py[k]:,.2f} vs model_core.js {js[name][k]:,.2f}"


@pytest.mark.parametrize('name', WINDOWS)
def test_python_matches_js_on_historical_paths(js_paths, name):
    c = window_case(*WINDOWS[name])
    P = c['paths']
    py = simulate(c['p'], house_g=P['house'], fund_g=P['fund'], rent_g=P['rent'], cpi_g=P['cpi'], loan_r=P['loanRate'],
                  reset=c.get('reset', 'tenure'), max_tenure_years=c.get('maxTenureYears', 30))
    for k in ('aNet', 'bNet'):
        assert abs(py[k] - js_paths[name][k]) < 1, f"{name} {k}: sim.py {py[k]:,.2f} vs model_core.js {js_paths[name][k]:,.2f}"
    assert py['loan_end_month'] == js_paths[name]['loanEndMonth']


def test_rate_rise_extends_tenure(js_paths):
    assert js_paths['Feb 2009, 10y (pre-2011 proxy/fallback, rising rates)']['loanEndMonth'] > 240


# synthetic loan-rate shocks after 2 years of a 20-year, 8% loan, 30-year horizon
SHOCKS = {
    'to 9.5%: extension would pass the 22y cap, so EMI rises to finish at the cap': (0.095, 22, 264),
    'to 20%: EMI no longer covers interest, forced up to finish by the 25y cap': (0.20, 25, 300),
}


@pytest.mark.parametrize('name', SHOCKS)
def test_loan_cap_and_no_negative_amortisation(name):
    rate, cap, end = SHOCKS[name]
    p, path = dict(BASE, horizon=30), [0.08] * 24 + [rate] * 336
    js = run_js([{'p': p, 'paths': {'loanRate': path}, 'maxTenureYears': cap}])[0]
    py = simulate(p, loan_r=path, max_tenure_years=cap)
    assert js['loanEndMonth'] == py['loan_end_month'] == end
    assert abs(py['aNet'] - js['aNet']) < 1 and abs(py['bNet'] - js['bNet']) < 1
    bal = [m['bal'] for m in py['path']]
    assert all(b2 <= b1 + 1e-6 for b1, b2 in zip(bal, bal[1:])), 'balance grew'
    assert bal[end - 1] < 1 and bal[end - 2] > 1


def test_base_case_golden(js):
    assert round(js['base case (20y)']['aNet']) == 36_749_656
    assert round(js['base case (20y)']['bNet']) == 69_395_179


def test_node_tests():
    """Calculator goldens (tests/golden.test.js) and backtest checks (tests/backtest.test.js)."""
    r = subprocess.run('node --test "tests/*.test.js"', shell=True, cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-3000:]
