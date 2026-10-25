"""Python port of the tool's model (web/model_core.js) for research and parity tests.

Optional monthly paths (month m at index m-1): house_g, fund_g, rent_g, cpi_g are monthly growth;
loan_r is the annual loan rate applying in each month (a change is a reset). reset='tenure' keeps the
EMI and moves the end date (capped at max_tenure_years from start); reset='emi' recomputes the EMI.
EMI is forced up when it stops covering interest. Rent and running costs step once a year.
Mirrors model_core.js line for line; tests/test_parity.py checks they agree to the rupee."""
import math


def _cum(a, N):
    c = [1.0]
    for i in range(N):
        c.append(c[i] * (1 + a[i]))
    return c


def simulate(p, house_g=None, fund_g=None, rent_g=None, cpi_g=None, loan_r=None, reset='tenure', max_tenure_years=30):
    N = int(round(p['horizon']*12)); loan = p['price']*(1-p['dpPct']); n = int(round(p['tenure']*12))
    for name, a in (('house_g', house_g), ('fund_g', fund_g), ('rent_g', rent_g), ('cpi_g', cpi_g), ('loan_r', loan_r)):
        if a is not None and len(a) < N:
            raise ValueError(f'{name} has {len(a)} months, need {N}')
    r = (loan_r[0] if loan_r is not None else p['loanRate'])/12
    emi = 0 if loan <= 0 else (loan/n if r == 0 else loan*r*(1+r)**n/((1+r)**n-1))   # as model_core.js
    n_end, max_n = n, int(round(max_tenure_years*12))
    purchase = p['price']*(p['stamp']+p['reg']+p['buyBrok'])+p['legal']; acq = purchase+loan*p['procFee']; basisH = p['price']+purchase
    needA = p['price']*p['dpPct']+acq+p['interiors']; dep = p['depMonths']*p['rent']; needB = dep+p['rentBrokMonths']*p['rent']+p['renterFurn']
    up = max(needA, needB)
    g = (1+p['equityRet']-p['ter'])**(1/12)-1; h = (1+p['appreciation'])**(1/12)-1
    H = _cum(house_g, N) if house_g is not None else None
    R = _cum(rent_g, N) if rent_g is not None else None
    C = _cum(cpi_g, N) if cpi_g is not None else None
    bal=loan; fA=up-needA; bA=fA; fB=up-needB; bB=fB; yI=yP=0.0; flows=[-up]; path=[]

    def annuity(left):
        return bal/left if r == 0 else bal*r*(1+r)**left/((1+r)**left-1)

    for m in range(1, N+1):
        y=(m-1)//12+1; k=(m-1)%12+1
        esc = C[12*(y-1)] if C is not None else (1+p['costEsc'])**(y-1)
        if loan_r is not None and m > 1 and loan_r[m-1]/12 != r:
            r = loan_r[m-1]/12
            if bal > 0.005:
                done = m-1
                if reset == 'emi':
                    emi = annuity(max(1, n_end-done))
                elif emi > bal*r:
                    need = bal/emi if r == 0 else -math.log(1-bal*r/emi)/math.log(1+r)
                    n_end = done + math.ceil(need-1e-9)
                    if n_end > max_n:
                        n_end = max(max_n, done+1); emi = annuity(n_end-done)
                else:                                   # EMI below interest: force it up to finish by the cap
                    n_end = max(max_n, done+1); emi = annuity(n_end-done)
        emiP = 0.0
        if bal > 0.005 and m <= n_end:
            it=bal*r; pr=min(emi-it, bal); emiP=it+pr; bal-=pr; yI+=it; yP+=pr
        cA = emiP + p['maint']*esc
        if k==12:
            cA += (p['propTax']+p['repairs']+p['insurance'])*esc
            if p['regime']=='old': cA -= p['slab']*(min(yI,2e5)+(min(yP,1.5e5) if p['claim80C'] else 0))
            yI=yP=0.0
        rent = p['rent']*R[12*(y-1)] if R is not None else p['rent']*(1+p['rentEsc'])**(y-1)
        cB = rent
        if k==1 and y>1: t=p['depMonths']*rent; cB += t-dep; dep=t
        b=max(cA,cB); sA=b-cA; sB=b-cB
        gm = fund_g[m-1] if fund_g is not None else g
        fA=fA*(1+gm)+sA; bA+=sA; fB=fB*(1+gm)+sB; bB+=sB; flows.append(-b)
        house = p['price']*H[m] if H is not None else p['price']*(1+h)**m
        path.append(liq(p, house, bal, fA, bA, fB, bB, dep, basisH))
    return dict(aNet=path[-1]['aNet'], bNet=path[-1]['bNet'], path=path, flows=flows, end=path[-1], loan_end_month=n_end)


def liq(p, hv, bal, fA, bA, fB, bB, dep, basisH):
    sc=hv*p['sellBrok']; pt=0 if p['sec54'] else max(0,hv-sc-basisH)*p['propLTCG']; tx=lambda f,b: max(0,f-b-p['ltcgExempt'])*p['eqLTCG']
    return dict(houseV=hv, bal=bal, aNet=hv-sc-pt-bal+fA-tx(fA,bA), bNet=fB-tx(fB,bB)+dep, fundB=fB)


BASE = dict(price=1e7, dpPct=0.25, loanRate=0.08, tenure=20, appreciation=0.073, stamp=0.07, reg=0.01, buyBrok=0.01, legal=20000, procFee=0.0025, interiors=1e6,
  maint=2000, propTax=50000, repairs=20000, insurance=1888, costEsc=0.05, rent=20000, rentEsc=0.07, rentBrokMonths=1, depMonths=2, renterFurn=300000,
  equityRet=0.124, ter=0.0032, regime='new', slab=0.312, claim80C=False, eqLTCG=0.13, ltcgExempt=125000, propLTCG=0.13, sellBrok=0.01, sec54=False, horizon=20)
if __name__ == '__main__':
    s = simulate(BASE); print('parity check  A %.4f Cr (tool 3.6750)   B %.4f Cr (tool 6.9395)' % (s['aNet']/1e7, s['bNet']/1e7))
    s = simulate(dict(BASE, regime='old', claim80C=True, horizon=12, tenure=15)); print('variant       A %.4f Cr   B %.4f Cr' % (s['aNet']/1e7, s['bNet']/1e7))
