"""Browser smoke tests (Playwright: Chromium, WebKit, Firefox). Serves web/ on a local port.

Each page loads with no console errors; the calculator shows the golden figures; the backtest headline matches
the engine run in Node; the Monte Carlo page at Standard quality and the default seed shows identical displayed
figures in all three engines (design §10: display-identical across engines)."""
import functools
import http.server
import json
import socketserver
import subprocess
import threading
from pathlib import Path

import pytest

playwright = pytest.importorskip('playwright.sync_api')
ROOT = Path(__file__).resolve().parents[1]
ENGINES = ('chromium', 'webkit', 'firefox')
PAGES = ('index.html', 'backtest.html', 'montecarlo.html', 'about.html', 'data-sources.html')
MC_FIELDS = ('vHead', 'vSub', 'sMed', 'sMedf', 'sEsB', 'sEsA', 'sA', 'sAf', 'sB', 'sBf', 'sCalc', 'grow')


@pytest.fixture(scope='module')
def base_url():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / 'web'))
    handler.log_message = lambda *a: None
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}'
    srv.shutdown()


@pytest.fixture(scope='module')
def browsers():
    with playwright.sync_playwright() as pw:
        launched = {name: getattr(pw, name).launch() for name in ENGINES}
        yield launched
        for b in launched.values():
            b.close()


def open_page(browser, url):
    ctx = browser.new_context(viewport={'width': 1280, 'height': 900})
    page = ctx.new_page()
    errors = []
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(url)
    page.wait_for_load_state('networkidle')
    return ctx, page, errors


@pytest.mark.parametrize('engine', ENGINES)
@pytest.mark.parametrize('name', PAGES)
def test_page_loads_without_console_errors(browsers, base_url, engine, name):
    ctx, page, errors = open_page(browsers[engine], f'{base_url}/{name}')
    page.wait_for_function("document.getElementById('site-updated') && document.getElementById('site-updated').textContent.startsWith('Data last updated')")
    if name == 'montecarlo.html':
        page.wait_for_function("document.getElementById('progL').textContent.startsWith('2,000 of 2,000')", timeout=60000)
    ctx.close()
    assert not errors, errors


@pytest.mark.parametrize('engine', ENGINES)
def test_calculator_golden_figures(browsers, base_url, engine):
    ctx, page, _ = open_page(browsers[engine], f'{base_url}/index.html')
    assert (page.text_content('#sA'), page.text_content('#sB')) == ('₹3.67 Cr', '₹6.94 Cr')
    ctx.close()


@pytest.fixture(scope='module')
def backtest_headline():
    js = ("const {backtestAll,market,BASE}=require('./tests/engine.js');"
          "const all=backtestAll(Object.assign({},BASE,{horizon:10}),market,10,{});"
          "process.stdout.write(JSON.stringify(all.results[all.results.length-1]));")
    one = json.loads(subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
    gap = one['bNet'] - one['aNet']
    a = abs(gap)
    amount = f'₹{a / 1e7:.2f} Cr' if a >= 1e7 else f'₹{a / 1e5:.2f} L'
    return ('Renting led by ' if gap >= 0 else 'Buying led by ') + amount


@pytest.mark.parametrize('engine', ENGINES)
def test_backtest_default_headline_matches_node(browsers, base_url, engine, backtest_headline):
    ctx, page, _ = open_page(browsers[engine], f'{base_url}/backtest.html')
    page.wait_for_function("document.getElementById('vHead').textContent.length > 0")
    assert page.text_content('#vHead') == backtest_headline
    ctx.close()


def test_monte_carlo_display_identical_across_engines(browsers, base_url):
    shown = {}
    for engine in ENGINES:
        ctx, page, errors = open_page(browsers[engine], f'{base_url}/montecarlo.html')
        page.wait_for_function("document.getElementById('progL').textContent.startsWith('2,000 of 2,000')", timeout=60000)
        shown[engine] = {f: page.inner_text('#' + f) for f in MC_FIELDS}
        ctx.close()
        assert not errors, (engine, errors)
    assert shown['chromium']['vHead'].startswith('Renting wins in')
    assert shown['webkit'] == shown['chromium'], {f: (shown['chromium'][f], shown['webkit'][f]) for f in MC_FIELDS if shown['webkit'][f] != shown['chromium'][f]}
    assert shown['firefox'] == shown['chromium'], {f: (shown['chromium'][f], shown['firefox'][f]) for f in MC_FIELDS if shown['firefox'][f] != shown['chromium'][f]}
