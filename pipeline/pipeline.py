"""Flat vs SIP data pipeline (prototype). Ingest -> monthly panel -> validate."""
import sqlite3, pandas as pd, numpy as np, json
AMFI_DB = '../data/funds.db'
SCHEMES = {'fund_reg':100822, 'fund_dir':120716, 'liquid':100868}   # UTI Nifty 50 (regular, direct), HDFC Liquid

def amfi(code):
    c = sqlite3.connect(AMFI_DB)
    s = pd.read_sql('select date, nav from nav where scheme_code=? order by date', c, params=(code,), parse_dates=['date']).set_index('date')['nav']
    s = s[s > 0]
    # splice face-value changes: a one-day jump > 5x is a re-denomination, not a return
    r = s / s.shift(1)
    for d in r[(r > 5) | (r < 0.2)].index:
        f = r[d]; s.loc[:d - pd.Timedelta(days=1)] *= f
        print(f'  spliced scheme {code} at {d.date()}: factor {f:.2f}')
    return s.resample('ME').last()

def fred(path):
    s = pd.read_csv(path, parse_dates=['date']).set_index('date')['value']
    s.index = s.index + pd.offsets.QuarterEnd(0)          # FRED dates quarter start; BIS value is the quarter's average
    s.index = s.index - pd.offsets.MonthEnd(1)             # centre on mid-quarter month end
    return s

def to_monthly_geometric(q):
    m = q.resample('ME').asfreq()
    return np.exp(np.log(m).interpolate())                  # log-linear between quarters

panel = pd.DataFrame({'nifty_px': pd.read_csv('raw/nifty_monthly.csv', index_col=0, parse_dates=True)['close']})
for k, code in SCHEMES.items(): panel[k] = amfi(code)
hpi_n = to_monthly_geometric(fred('raw/fred_QINN628BIS.csv'))
hpi_r = to_monthly_geometric(fred('raw/fred_QINR628BIS.csv'))
panel['house_idx'] = hpi_n
panel['cpi'] = hpi_n / hpi_r * 100                          # implied CPI (2010=100) from BIS nominal/real pair
panel = panel[panel.index < '2026-10-01']

# ---- validation ----
rep = {}
for c in panel:
    s = panel[c].dropna()
    r = s.pct_change().dropna()
    rep[c] = dict(start=str(s.index[0].date()), end=str(s.index[-1].date()), months=len(s),
                  gaps=int(panel[c].loc[s.index[0]:s.index[-1]].isna().sum()),
                  cagr=round(((s.iloc[-1]/s.iloc[0])**(12/(len(s)-1))-1)*100,2),
                  worst_month=round(r.min()*100,1), best_month=round(r.max()*100,1))
both = panel[['nifty_px','fund_reg']].dropna().pct_change().dropna()
rep['_check_fund_vs_index_corr'] = round(both.corr().iloc[0,1],4)
cpi_y = panel['cpi'].dropna(); rep['_check_cpi_avg_inflation'] = round(((cpi_y.iloc[-1]/cpi_y.iloc[0])**(12/(len(cpi_y)-1))-1)*100,2)
panel.to_csv('panel_monthly.csv')
print(json.dumps(rep, indent=1))
