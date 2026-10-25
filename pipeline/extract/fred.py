"""BIS residential property prices for India via FRED's public CSV endpoint (no API key).
QINN628BIS = nominal, QINR628BIS = real (CPI-deflated). Quarterly, 2010=100, dated at quarter start."""
import io

import pandas as pd

from pipeline.extract.common import fetch, months_ago

SERIES = ('QINN628BIS', 'QINR628BIS')
URL = 'https://fred.stlouisfed.org/graph/fredgraph.csv?id={}'
EXPECT = ('2009-01', months_ago(12), 'Q')   # BIS publishes about two quarters late


def parse(body, series_id):
    df = pd.read_csv(io.BytesIO(body), na_values='.')
    if list(df.columns) != ['observation_date', series_id]:   # FRED has renamed this header before
        raise ValueError(f'unexpected columns {list(df.columns)}')
    return df.set_index(pd.to_datetime(df['observation_date']))[series_id].dropna().astype(float)


def main():
    return {sid: fetch(f'fred_{sid}', URL.format(sid), 'csv', lambda b, sid=sid: parse(b, sid), EXPECT) for sid in SERIES}


if __name__ == '__main__':
    main()
