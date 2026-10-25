"""MoSPI CPI, all-India urban, monthly: general index and the housing/rent index.

Uses the open endpoints of api.mospi.gov.in that MoSPI's own MCP server calls (no login or token).
api.mospi.gov.in needs legacy TLS renegotiation enabled; certificates are still verified.
Base 2012 covers Jan 2011 to Dec 2025 ('Back' series to May 2013, 'Current' from Jan 2013).
Base 2024 covers Jan 2025 onwards, with COICOP 2018 groups: rent is group 04.1 'Actual rental
payments made for housing', not the old 'Housing' group. Linking the bases happens in transform."""
import json

import pandas as pd

from pipeline.extract.common import fetch, months_ago

API = 'https://api.mospi.gov.in/api/cpi/'
Q2012 = 'getCPIIndex?base_year=2012&series={series}&state_code=99&sector_code=2&group_code={group}&limit=200&Format=JSON'
# Base 2024 allows only 100 rows a call and rent returns 4 detail rows a month, so ask one year at a time.
Q2024 = 'getCPIData?base_year=2024&series=Current&year={year}&state_code=1&sector_code=2&division_code={division}{extra}&limit=100&Format=JSON'

# source name -> (query, which rows to keep, (first month, must reach at least, freq))
SERIES = {
    'mospi_cpi2012_urban_general':      (Q2012.format(series='Current', group=0), ('subgroup', 'General-Overall'), ('2013-01', '2025-12', 'M')),
    'mospi_cpi2012back_urban_general':  (Q2012.format(series='Back', group=0),    ('subgroup', 'General-Overall'), ('2011-01', '2013-05', 'M')),
    'mospi_cpi2012_urban_housing':      (Q2012.format(series='Current', group=4), ('subgroup', 'Housing-Overall'), ('2013-01', '2025-12', 'M')),
    'mospi_cpi2012back_urban_housing':  (Q2012.format(series='Back', group=4),    ('subgroup', 'Housing-Overall'), ('2011-01', '2013-05', 'M')),
}
LATEST = months_ago(2)   # CPI for a month is released around the 12th of the next
for y in range(2025, int(LATEST[:4]) + 1):
    full = (f'{y}-01', min(f'{y}-12', LATEST), 'M')
    SERIES[f'mospi_cpi2024_urban_general_{y}'] = (Q2024.format(year=y, division=0, extra=''), ('division', 'CPI (General)'), full)
    SERIES[f'mospi_cpi2024_urban_rent_{y}'] = (Q2024.format(year=y, division=4, extra='&group_code=8'), ('code', '04.1'), full)


def parse(body, keep):
    d = json.loads(body)
    meta = d.get('meta_data') or {}
    if not d.get('statusCode') or not d.get('data'):
        raise ValueError(f"API said {d.get('msg')!r}")
    if meta.get('totalPages', 1) != 1:
        raise ValueError(f'response has {meta["totalPages"]} pages; paging not implemented')
    field, value = keep
    rows = [r for r in d['data'] if r.get(field) == value]
    s = pd.Series({pd.to_datetime(f"{r['month']} {r['year']}", format='%B %Y'): float(r['index']) for r in rows})
    if len(s) != len(rows):
        raise ValueError('duplicate months in response')
    return s.sort_index()


def main():
    return {name: fetch(name, API + q, 'json', lambda b, keep=keep: parse(b, keep), expect, legacy_tls=True)
            for name, (q, keep, expect) in SERIES.items()}


if __name__ == '__main__':
    main()
