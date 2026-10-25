"""Python port of the tool's model (model_core.js), generalised to accept month-by-month paths."""
import numpy as np
def simulate(p, house_g=None, fund_g=None):
    N = int(round(p['horizon']*12)); loan = p['price']*(1-p['dpPct']); r = p['loanRate']/12; n = int(round(p['tenure']*12))
    emi = 0 if loan <= 0 else (loan/n if r == 0 else loan*r*(1+r)**n/((1+r)**n-1))   # as model_core.js
    purchase = p['price']*(p['stamp']+p['reg']+p['buyBrok'])+p['legal']; acq = purchase+loan*p['procFee']; basisH = p['price']+purchase
    needA = p['price']*p['dpPct']+acq+p['interiors']; dep = p['depMonths']*p['rent']; needB = dep+p['rentBrokMonths']*p['rent']+p['renterFurn']
    up = max(needA, needB)
    g = (1+p['equityRet']-p['ter'])**(1/12)-1; h = (1+p['appreciation'])**(1/12)-1
    hg = np.full(N, h) if house_g is None else np.asarray(house_g[:N]); fg = np.full(N, g) if fund_g is None else np.asarray(fund_g[:N])
    bal=loan; fA=up-needA; bA=fA; fB=up-needB; bB=fB; yI=yP=0.0; house=p['price']; flows=[-up]; path=[]
    for m in range(1, N+1):
        y=(m-1)//12+1; k=(m-1)%12+1; esc=(1+p['costEsc'])**(y-1); emiP=0.0
        if bal>0.005 and m<=n:
            it=bal*r; pr=min(emi-it, bal); emiP=it+pr; bal-=pr; yI+=it; yP+=pr
        cA = emiP + p['maint']*esc
        if k==12:
            cA += (p['propTax']+p['repairs']+p['insurance'])*esc
            if p['regime']=='old': cA -= p['slab']*(min(yI,2e5)+(min(yP,1.5e5) if p['claim80C'] else 0))
            yI=yP=0.0
        rent = p['rent']*(1+p['rentEsc'])**(y-1); cB = rent
        if k==1 and y>1: t=p['depMonths']*rent; cB += t-dep; dep=t
        b=max(cA,cB); sA=b-cA; sB=b-cB
        fA=fA*(1+fg[m-1])+sA; bA+=sA; fB=fB*(1+fg[m-1])+sB; bB+=sB; house*=1+hg[m-1]; flows.append(-b)
        path.append(liq(p, house, bal, fA, bA, fB, bB, dep, basisH))
    return dict(aNet=path[-1]['aNet'], bNet=path[-1]['bNet'], path=path, flows=flows, end=path[-1])
def liq(p, hv, bal, fA, bA, fB, bB, dep, basisH):
    sc=hv*p['sellBrok']; pt=0 if p['sec54'] else max(0,hv-sc-basisH)*p['propLTCG']; tx=lambda f,b: max(0,f-b-p['ltcgExempt'])*p['eqLTCG']
    return dict(houseV=hv, aNet=hv-sc-pt-bal+fA-tx(fA,bA), bNet=fB-tx(fB,bB)+dep, fundB=fB)
BASE = dict(price=1e7, dpPct=0.25, loanRate=0.08, tenure=20, appreciation=0.073, stamp=0.07, reg=0.01, buyBrok=0.01, legal=20000, procFee=0.0025, interiors=1e6,
  maint=2000, propTax=50000, repairs=20000, insurance=1888, costEsc=0.05, rent=20000, rentEsc=0.07, rentBrokMonths=1, depMonths=2, renterFurn=300000,
  equityRet=0.124, ter=0.0032, regime='new', slab=0.312, claim80C=False, eqLTCG=0.13, ltcgExempt=125000, propLTCG=0.13, sellBrok=0.01, sec54=False, horizon=20)
if __name__ == '__main__':
    s = simulate(BASE); print('parity check  A %.4f Cr (tool 3.6750)   B %.4f Cr (tool 6.9395)' % (s['aNet']/1e7, s['bNet']/1e7))
    s = simulate(dict(BASE, regime='old', claim80C=True, horizon=12, tenure=15)); print('variant       A %.4f Cr   B %.4f Cr' % (s['aNet']/1e7, s['bNet']/1e7))
