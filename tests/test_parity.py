"""Parity: the research port (pipeline/sim.py) must agree with the canonical engine (web/model_core.js)
to the rupee on final A and B, after sale and tax. Also runs the calculator golden tests, so
`python -m pytest tests` is the one command for everything."""
import json
import subprocess
from pathlib import Path

import pytest

from pipeline.sim import BASE, simulate

ROOT = Path(__file__).resolve().parents[1]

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


@pytest.fixture(scope='module')
def js():
    inputs = [dict(BASE, **c) for c in CASES.values()]
    out = subprocess.run(['node', str(ROOT / 'tests' / 'parity_runner.js')], input=json.dumps(inputs),
                         capture_output=True, text=True, check=True).stdout
    return dict(zip(CASES, json.loads(out)))


@pytest.mark.parametrize('name', CASES)
def test_python_matches_js_to_the_rupee(js, name):
    py = simulate(dict(BASE, **CASES[name]))
    for k in ('aNet', 'bNet'):
        assert abs(py[k] - js[name][k]) < 1, f"{name} {k}: sim.py {py[k]:,.2f} vs model_core.js {js[name][k]:,.2f}"


def test_base_case_golden(js):
    assert round(js['base case (20y)']['aNet']) == 36_749_656
    assert round(js['base case (20y)']['bNet']) == 69_395_179


def test_calculator_goldens():
    r = subprocess.run('node --test "tests/*.test.js"', shell=True, cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-2000:]
