"""Mutual fund NAV history from api.mfapi.in (AMFI data, free, no key; one call per scheme per run).

Fallback, not downloaded by default: the AMFI archive in github.com/captn3m0/historical-mf-data
(release asset funds.db.zst, ~380 MB SQLite, table nav(scheme_code, date, nav))."""
import json

import pandas as pd

from pipeline.extract.common import fetch, months_ago

# code: (name, first month of NAV history)
SCHEMES = {100822: ('UTI Nifty 50 Index Fund, regular growth', '2006-04'),
           120716: ('UTI Nifty 50 Index Fund, direct growth', '2013-01'),
           100868: ('HDFC Liquid Fund, regular growth', '2006-04')}
URL = 'https://api.mfapi.in/mf/{}'


def parse(body, code):
    d = json.loads(body)
    if d.get('status') != 'SUCCESS' or int(d['meta']['scheme_code']) != code:
        raise ValueError(f"status {d.get('status')!r}, scheme {d.get('meta', {}).get('scheme_code')!r}")
    s = pd.Series({pd.to_datetime(r['date'], format='%d-%m-%Y'): float(r['nav']) for r in d['data']})
    return s[s > 0].sort_index()


def main():
    return {code: fetch(f'mfapi_{code}', URL.format(code), 'json', lambda b, code=code: parse(b, code),
                  (SCHEMES[code][1], months_ago(1), 'M')) for code in SCHEMES}


if __name__ == '__main__':
    main()
