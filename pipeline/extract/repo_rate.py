"""RBI policy repo rate, daily, from the BIS central bank policy rates dataset (WS_CBPOL).

BIS compiles it from the Reserve Bank of India; its metadata says the series is the official repo
rate from 3 Apr 2001 (the bank rate before). Free SDMX API, no key; reuse requires citing the BIS."""
import io

import pandas as pd

from pipeline.extract.common import fetch, months_ago

URL = 'https://stats.bis.org/api/v1/data/WS_CBPOL/D.IN/all?format=csv&detail=dataonly&startPeriod=2001-04-03'


def parse(body):
    df = pd.read_csv(io.BytesIO(body))
    if not {'TIME_PERIOD', 'OBS_VALUE'} <= set(df.columns) or set(df['REF_AREA']) != {'IN'}:
        raise ValueError(f'unexpected columns or area: {list(df.columns)}')
    s = df.set_index(pd.to_datetime(df['TIME_PERIOD']))['OBS_VALUE'].astype(float)
    return s.dropna() / 100    # weekends and holidays are NaN; store as a decimal like the engine (0.055)


def main():
    return fetch('bis_repo_rate_india', URL, 'csv', parse, ('2001-04', months_ago(2), 'M'))


if __name__ == '__main__':
    main()
