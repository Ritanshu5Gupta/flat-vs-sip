import pandas as pd, numpy as np, json
from sim import simulate, BASE
from pathlib import Path
P = pd.read_csv(Path(__file__).resolve().parents[1] / 'data/processed/panel_monthly.csv', index_col=0, parse_dates=True)
P['cpi'] = P['cpi_implied']   # the deflator behind the results recorded in CLAUDE.md
hg = P['house_idx'].pct_change(); fg = P['fund_reg'].pct_change()
def run(H):
    N=H*12; out=[]
    idx = P.index
    for i,d in enumerate(idx):
        j=i+N
        if j>=len(idx) or pd.isna(P['house_idx'].iloc[i]) or pd.isna(P['house_idx'].iloc[j]) or pd.isna(P['fund_reg'].iloc[i]): continue
        h=hg.iloc[i+1:j+1].values; f=fg.iloc[i+1:j+1].values
        if np.isnan(h).any() or np.isnan(f).any(): continue
        s=simulate(dict(BASE, horizon=H), h, f)
        defl=P['cpi'].iloc[j]/P['cpi'].iloc[i]
        out.append(dict(start=d.strftime('%b %Y'), A=s['aNet'], B=s['bNet'], Ar=s['aNet']/defl, Br=s['bNet']/defl,
            hc=(P['house_idx'].iloc[j]/P['house_idx'].iloc[i])**(1/H)-1, fc=(P['fund_reg'].iloc[j]/P['fund_reg'].iloc[i])**(1/H)-1, infl=defl**(1/H)-1))
    return pd.DataFrame(out)
for H in (15,10):
    d=run(H); s=simulate(dict(BASE,horizon=H))
    print(f"\n=== {H}-year windows: {len(d)} starts, {d.start.iloc[0]} to {d.start.iloc[-1]} ===")
    print(f"tool's smooth case:  A {s['aNet']/1e7:.2f} Cr  B {s['bNet']/1e7:.2f} Cr")
    print(f"history, nominal:    A {d.A.median()/1e7:.2f} Cr median ({d.A.min()/1e7:.2f}-{d.A.max()/1e7:.2f})   B {d.B.median()/1e7:.2f} Cr median ({d.B.min()/1e7:.2f}-{d.B.max()/1e7:.2f})")
    print(f"history, real (start-date ₹): A {d.Ar.median()/1e7:.2f}  B {d.Br.median()/1e7:.2f}   B ahead in {int((d.B>d.A).sum())}/{len(d)}")
    print(f"realised flat growth {d.hc.min()*100:.1f}-{d.hc.max()*100:.1f}%  fund {d.fc.min()*100:.1f}-{d.fc.max()*100:.1f}%  inflation {d.infl.median()*100:.1f}%")
    if H==10:
        for k in [0,24,48,len(d)-1]: r=d.iloc[k]; print(f"  start {r.start}: flat {r.hc*100:.1f}%/yr fund {r.fc*100:.1f}%/yr -> A {r.A/1e7:.2f} B {r.B/1e7:.2f} Cr")
    d.to_csv(f'bt_{H}y.csv',index=False)
