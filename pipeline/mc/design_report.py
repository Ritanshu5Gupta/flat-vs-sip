"""Regenerate every figure in docs/monte_carlo_design.md from committed code (design rule E).

Data statistics come from pipeline/mc/estimate.py; simulation figures from the committed JS simulator, run
through Node by pipeline/mc/report.js. Each figure lives between <!-- generated:begin NAME --> and
<!-- generated:end NAME --> markers; tests/test_design_doc.py fails if the committed doc differs.

Run: python -m pipeline.mc.design_report          (rewrites the doc and docs/mc_design_numbers.json)
     python -m pipeline.mc.design_report --check  (exit 1 if the doc is stale)"""
import json
import math
import re
import subprocess
import sys
from pathlib import Path

from pipeline.mc import estimate

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / 'docs' / 'monte_carlo_design.md'
NUMBERS = ROOT / 'docs' / 'mc_design_numbers.json'

pc = lambda x, d=1: f'{x * 100:.{d}f}%'
pts = lambda x: f'{x * 100:+.1f} pts'
f2 = lambda x: f'{x:.2f}'
cr = lambda x: ('−' if x < 0 else '+') + f'₹{abs(x) / 1e7:.2f} Cr'


def numbers():
    market = json.loads((ROOT / 'web' / 'data' / 'market.json').read_text(encoding='utf-8'))
    sim = subprocess.run(['node', str(ROOT / 'pipeline' / 'mc' / 'report.js')], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    data = {k: (v.tolist() if hasattr(v, 'tolist') else v) for k, v in estimate.stats(market).items()}
    return {'data': json.loads(json.dumps(data, default=float)), 'sim': json.loads(sim)}


def blocks(n):
    d, s = n['data'], n['sim']
    b = {}
    b['meta'] = (f"Figures generated from `market.json` built at commit `{(s['meta']['generated_from'] or '')[:7]}` (pipeline "
                 f"{s['meta']['pipeline_version']}, data to {s['meta']['panel_end']}); simulations: seed {s['meta']['seed']}, "
                 f"{s['meta']['standard']:,} paths per sensitivity (Standard), {s['meta']['precise']:,} for the base case (Precise), "
                 f"{s['meta']['vr_paths']:,} house-only paths per variance-ratio row, calculator defaults with a {s['base']['horizon']}-year horizon.")
    b['data-series'] = '\n'.join([
        '| Series | n | Mean (ann.) | Vol (ann.) | Notes |', '|---|---|---|---|---|',
        f"| Equity (fund NAV, monthly log) | {d['eq_n']} | {pc(d['eq_mean'])} (SE {pc(d['eq_mean_se'])}) | {pc(d['eq_vol'])} | skew {f2(d['eq_skew'])}, "
        f"excess kurtosis {f2(d['eq_kurt'])}, worst month {pc(d['eq_worst'])}, max drawdown {pc(d['eq_maxdd'], 0)}; AC(1) {f2(d['eq_ac1'])}, "
        f"AC(1) of x² {f2(d['eq_ac1_sq'])}, Ljung–Box Q(6) on x² {d['eq_lb6']:.1f} (5% critical 12.6); 2008–09 = {pc(d['eq_crash_share'], 0)} of the sum of squares |",
        f"| House (BIS, quarterly log, published points) | {d['h_n']} | {pc(d['h_mean'])} | {pc(d['h_vol'])} | AC(1..4) "
        f"{', '.join(f2(x) for x in d['h_ac'])} (SE {f2(d['alpha_se'])}); {d['h_falls']} falling quarters (worst {pc(d['h_worst'], 2)}); "
        f"annual (Feb→Feb) vol {pc(d['h_annual_vol'])} |",
        f"| Rent (monthly log, 2011+) | {d['rent_n']} | {pc(d['rent_mean'])} | {pc(d['rent_vol'])} raw / {pc(d['rent_vol_des'])} deseasonalised | "
        f"month dummies explain {pc(d['rent_r2_month'], 0)} of monthly variance; YoY AC(12) {f2(d['rent_yoy_ac12'])} |",
        f"| CPI urban (monthly log, 2011+) | {d['cpi_n']} | {pc(d['cpi_mean'])} | {pc(d['cpi_vol'])} / {pc(d['cpi_vol_des'])} | month dummies explain "
        f"{pc(d['cpi_r2_month'], 0)}; YoY corr with rent {f2(d['rent_cpi_yoy_corr'])}; quarterly rent-on-CPI slope {f2(d['rent_on_cpi_slope'])}, R² {f2(d['rent_on_cpi_r2'])} |",
        f"| Repo (quarter-end changes) | {d['repo_n']} | — | {d['repo_vol'] * 100:.2f} pts/yr | {pc(d['repo_zero_share'], 0)} of quarters unchanged; "
        f"AC(1) of changes {f2(d['repo_ac1'])}; range {pc(d['repo_min'])}–{pc(d['repo_max'])} |"])
    b['data-correlations'] = (f"On the {d['corr_n']} quarterly blocks the simulator uses: equity ↔ house {f2(d['corr_eq_house'])} observed, "
                              f"{f2(d['corr_eq_house_star'])} de-smoothed; equity ↔ Δrepo {f2(d['corr_eq_repo'])}; house (de-smoothed) ↔ Δrepo "
                              f"{f2(d['corr_house_star_repo'])}. Standard error of a correlation near zero ≈ {f2(1 / d['corr_n'] ** 0.5)}.")
    names = {'eq': 'Equity (`equityRet − ter`)', 'house': 'House index', 'rent': 'Rent', 'cpi': 'CPI (`costEsc`)'}
    b['drift'] = '\n'.join(['| Driver | Input | Median CAGR before calibration | Median CAGR after (Precise) | Arithmetic mean of yearly returns |', '|---|---|---|---|---|'] +
        [f"| {names[k]} | {pc(v['target'], 2)} | {pc(v['uncal_median'], 2)} | {pc(v['median'], 2)} | {pc(v['arith'], 2)} |" for k, v in s['drift'].items()])
    w = s['window']; diff = w['P60']['P'] - w['P67']['P']
    b['window'] = (f"60 vs 67 quarters: P(renting wins) {pc(w['P60']['P'])} vs **{pc(w['P67']['P'])}** (difference {pts(diff)}, "
                   f"each ± {pc(w['P67']['se'])}). Owner's rule: a user-facing limitation only if above 3 pts: "
                   f"**{'yes' if abs(diff) > 0.03 else 'no'}**.")
    b['vr-data'] = f"Data (de-smoothed, {d['hs_n']} quarters): **VR(4) {f2(d['hs_vr'][0])}, VR(8) {f2(d['hs_vr'][1])}, VR(16) {f2(d['hs_vr'][2])}**."
    target = d['hs_vr']
    rows = ['| Generator | Path length | VR(4) | VR(8) | VR(16) | RMSE vs data | Spread of 20-year cumulative log growth | Longest verbatim stretch | Share of history used | P(renting wins) |',
            '|---|---|---|---|---|---|---|---|---|---|']
    label = {'1': 'Block b = 1 (i.i.d.)', '4': 'Block b = 4', '8': 'Block b = 8', '12': '**Block b = 12 (chosen)**', '16': 'Block b = 16', '24': 'Block b = 24',
             'ar-aic': f"AR-sieve, AIC (AR({s['ar']['aic']['p']}))", 'ar4': 'AR-sieve, AR(4)'}
    for key, v in s['vr'].items():
        for Q in ('67', '80'):
            r = v[Q]; rmse = (sum((r[f'vr{k}'] - t) ** 2 for k, t in zip((4, 8, 16), target)) / 3) ** 0.5
            rows.append(f"| {label[key]} | {Q} | {f2(r['vr4'])} | {f2(r['vr8'])} | {f2(r['vr16'])} | {f2(rmse)} | {r['spread']:.3f} | "
                        f"{'—' if r['longest'] is None else f'{r["longest"]:.0f} q'} | "
                        f"{'—' if r['used'] is None else pc(r['used'], 0)} | {pc(v['P']) + ' ± ' + pc(v['se']) if 'P' in v and Q == '80' else ''} |")
    b['vr'] = '\n'.join(rows)
    b['ar'] = (f"AR-sieve fits (OLS on the demeaned de-smoothed series, no constant): AIC picks AR({s['ar']['aic']['p']}) with φ = "
               f"{', '.join(f'{x:.3f}' for x in s['ar']['aic']['phi'])}; the forced AR(4) has φ = {', '.join(f'{x:.3f}' for x in s['ar']['ar4']['phi'])}.")
    b['geltner'] = '\n'.join(['| | Observed | Geltner α̂ |', '|---|---|---|',
        f"| α̂ (SE) | — | {d['alpha']:.3f} ({d['alpha_se']:.3f}) |",
        f"| Quarterly vol, annualised | {pc(d['h_vol'])} | {pc(d['hs_vol'])} |",
        f"| AC(1..4) | {', '.join(f2(x) for x in d['h_ac'])} | {', '.join(f2(x) for x in d['hs_ac'])} |",
        f"| VR(4 / 8 / 16) | {' / '.join(f2(x) for x in d['h_vr'])} | {' / '.join(f2(x) for x in d['hs_vr'])} |",
        f"| Falling quarters (worst) | {d['h_falls']} of {d['h_n']} ({pc(d['h_worst'], 2)}) | {d['hs_falls']} of {d['hs_n']} ({pc(d['hs_worst'], 2)}) |",
        f"| Corr with equity (same blocks) | {f2(d['corr_eq_house'])} | {f2(d['corr_eq_house_star'])} |"])
    f = s['flat']; T = s['base']['horizon']
    rows = ['| σ_flat | Log SD over 20 years | 90% range of your flat’s sale price ÷ index path | Mean ÷ median | P(renting wins) |', '|---|---|---|---|---|']
    for sig in ('0', '0.05', '0.1'):
        sv = float(sig); sdv = sv * math.sqrt(T)
        rows.append(f"| {pc(sv, 0)}{' (default)' if sig == '0.05' else ''} | {sdv:.3f}{f' (simulated {f["sim_sd"]:.3f})' if sig == '0.05' else ''} | "
                    f"{math.exp(-1.6449 * sdv):.2f} – {math.exp(1.6449 * sdv):.2f} | {math.exp(sdv * sdv / 2):.3f} | {pc(f[sig]['P'])} ± {pc(f[sig]['se'])} |")
    b['flat'] = '\n'.join(rows) + f"\n\nCombined with index uncertainty (de-smoothed blocks and α draws), the total 20-year log SD of the flat's value at the default is **{f['total_sd']:.2f}**."
    r = s['rho']; base0 = r['0']['P']
    rows = ['| ρ (equity, house) | Realised quarterly correlation | P(renting wins) | Change vs ρ = 0 |', '|---|---|---|---|']
    for k in ('-0.3', '0', '0.3'):
        rows.append(f"| {k if k != '0' else '**0 (default)**'} | {r[k]['realised']:+.3f} | {pc(r[k]['P'])} ± {pc(r[k]['se'])} | {'—' if k == '0' else pts(r[k]['P'] - base0)} |")
    mx = max(abs(r['-0.3']['P'] - base0), abs(r['0.3']['P'] - base0))
    b['rho'] = '\n'.join(rows) + (f"\n\nLargest move from the default: **{mx * 100:.1f} pts**; the 3-pt rule says **{'surface' if mx > 0.03 else 'not required'}**. "
                                  "Owner's decision: surfaced in the page limitations regardless.")
    b['limit-rho'] = (f"If they tend to move together, renting's chance is about {abs(r['0.3']['P'] - base0) * 100:.0f} pts higher; "
                      f"if they move oppositely, about {abs(r['-0.3']['P'] - base0) * 100:.0f} pts lower.")
    g = s['base']
    b['base'] = '\n'.join([
        f"- **P(renting wins), Precise ({s['meta']['precise']:,} paths): {pc(g['P'])} ± {pc(g['se'])}**; Standard ({s['meta']['standard']:,}): {pc(g['P_std'])} ± {pc(g['se_std'])}.",
        f"- Final gap B − A, nominal: P5 {cr(g['gap']['p5'])}, P50 {cr(g['gap']['p50'])}, P95 {cr(g['gap']['p95'])}; the calculator's smooth gap is {cr(g['calc_gap'])}.",
        f"- Expected shortfall: in the worst 5% of paths for renting, the gap averages {cr(g['gap']['esLow'])}; in the worst 5% for buying, {cr(g['gap']['esHigh'])}.",
        f"- Real (start-year rupees): P50 {cr(g['gapReal']['p50'])}, P5 {cr(g['gapReal']['p5'])}, P95 {cr(g['gapReal']['p95'])}."])
    return b


def render(text, b):
    for name, body in b.items():
        pat = re.compile(rf'(<!-- generated:begin {re.escape(name)} -->\n).*?(<!-- generated:end {re.escape(name)} -->)', re.S)
        if not pat.search(text):
            raise KeyError(f'doc has no generated block {name!r}')
        text = pat.sub(lambda m: m.group(1) + body + '\n' + m.group(2), text)
    left = set(re.findall(r'<!-- generated:begin (\S+) -->', text)) - set(b)
    if left:
        raise KeyError(f'doc blocks with no generator: {sorted(left)}')
    return text


def main(check=False):
    n = numbers()
    old = DOC.read_text(encoding='utf-8')
    new = render(old, blocks(n))
    if check:
        if new != old:
            sys.exit('docs/monte_carlo_design.md is stale: run python -m pipeline.mc.design_report')
        return
    DOC.write_text(new, encoding='utf-8', newline='\n')
    NUMBERS.write_text(json.dumps(n, indent=1) + '\n', encoding='utf-8', newline='\n')
    print('regenerated', DOC.relative_to(ROOT), 'and', NUMBERS.relative_to(ROOT))


if __name__ == '__main__':
    main(check='--check' in sys.argv)
