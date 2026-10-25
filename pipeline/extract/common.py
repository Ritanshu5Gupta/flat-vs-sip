"""Shared download, cache and manifest logic for every extractor.

fetch() downloads a URL at most once per day per source, saves the untouched bytes to
pipeline/raw/<source>/<YYYY-MM-DD>.<ext>, and records provenance in pipeline/raw/manifest.json.
"""
import datetime as dt
import hashlib
import json
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

RAW = Path(__file__).resolve().parents[1] / 'raw'
TIMEOUT = 60                 # seconds per attempt
BACKOFF = (2, 8, 30)         # seconds to wait before retries 1, 2, 3
USER_AGENT = 'flat-vs-sip-pipeline/0.2 (+https://github.com/Ritanshu5Gupta/flat-vs-sip)'


class ExtractError(RuntimeError):
    pass


def _download(url, legacy_tls=False):
    ctx = ssl.create_default_context()   # certificates are always verified
    if legacy_tls:   # server lacks RFC 5746 secure renegotiation; OpenSSL 3 refuses it by default
        ctx.options |= ssl.OP_LEGACY_SERVER_CONNECT
    last = None
    for attempt, wait in enumerate((0,) + BACKOFF, start=1):
        if wait:
            print(f'  retry {attempt - 1} in {wait}s after: {last}')
            time.sleep(wait)
        try:
            req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
            with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:   # 4xx means our request is wrong; retrying won't help
                raise ExtractError(f'{url} returned HTTP {e.code}: {e.read()[:300]!r}') from e
            last = f'HTTP {e.code}'
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = repr(e)
    raise ExtractError(f'{url} failed after {len(BACKOFF) + 1} attempts; last error: {last}')


def months_ago(n):
    """'YYYY-MM' of the month n months before this one."""
    return str(pd.Timestamp.today().to_period('M') - n)


def check_coverage(s, start, min_end, freq):
    """Fail unless `s` has data in every period from `start` to its last date, and reaches `min_end`.
    Catches truncated responses (e.g. an API quietly capping rows) whichever end they cut."""
    got = s.index.to_period(freq).unique()
    want = pd.period_range(start, got.max(), freq=freq)
    if got.min() > pd.Period(start, freq):
        raise ValueError(f'starts {got.min()}, expected {start}: response looks truncated')
    if got.max() < pd.Period(min_end, freq):
        raise ValueError(f'ends {got.max()}, expected at least {min_end}: response looks truncated or stale')
    missing = want.difference(got)
    if len(missing):
        raise ValueError(f'{len(want) - len(missing)} of {len(want)} expected periods present; missing {[str(m) for m in missing[:5]]}')


def _load_manifest():
    p = RAW / 'manifest.json'
    return json.loads(p.read_text()) if p.exists() else {}


def fetch(source, url, ext, parse, expect, today=None, legacy_tls=False):
    """Return the parsed series for `source`, downloading only if today's raw file is missing.

    `parse(bytes) -> pandas.Series` indexed by date. It must raise on anything unexpected.
    `expect` = (start, min_end, freq) for check_coverage().
    A response that fails either is kept as <date>.<ext>.bad and never used as cache.
    """
    today = today or dt.date.today().isoformat()
    path = RAW / source / f'{today}.{ext}'
    cached = path.exists()
    body = path.read_bytes() if cached else _download(url, legacy_tls)
    try:
        s = parse(body)
        if s.empty:
            raise ExtractError('parsed zero rows')
        check_coverage(s, *expect)
    except Exception as e:
        bad = path.with_name(path.name + '.bad')
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_bytes(body)
        raise ExtractError(f'{source}: bad response from {url} ({e}); saved to {bad}') from e
    if not cached:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)

    m = _load_manifest()
    prev, rel = m.get(source, {}), path.relative_to(RAW).as_posix()
    m[source] = {
        'source': source,
        'url': url,
        'file': rel,
        'fetched_at': prev['fetched_at'] if cached and prev.get('file') == rel
                      else dt.datetime.now().astimezone().isoformat(timespec='seconds'),
        'rows': int(len(s)),
        'first': str(s.index.min().date()),
        'last': str(s.index.max().date()),
        'sha256': hashlib.sha256(body).hexdigest(),
    }
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / 'manifest.json').write_text(json.dumps(dict(sorted(m.items())), indent=1) + '\n', newline='\n')
    print(f"  {source}: {'cached' if cached else 'downloaded'} {m[source]['rows']} rows, "
          f"{m[source]['first']} to {m[source]['last']}")
    return s
