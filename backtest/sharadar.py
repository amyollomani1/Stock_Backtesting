"""Fetch from the Sharadar API and keep every answer in data/, so each is downloaded once.

Uses curl because Python's urllib fails to connect to this API on this Mac. The key is passed on
stdin so that it never shows up in the process list.
"""
import io
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from .config import API_URL, DATA_DIR, ROOT

ROW_LIMIT = 100_000
MAX_TICKERS, TICKER_CHARS = 30, 200               # per request
PARALLEL = 2                                       # more than this runs into the rate limit


def _api_key():
    for line in (ROOT / ".env").read_text().splitlines():
        name, _, value = line.partition("=")
        if name.strip() == "SHARADAR_API_KEY":
            return value.strip().strip("\"'")
    raise SystemExit("SHARADAR_API_KEY is missing from .env")


def _get(path):
    """Return the body of a request, waiting and retrying when the server asks for it."""
    for attempt in range(8):
        done = subprocess.run(
            ["curl", "-sS", "--http1.1", "-m", "180", "-K", "-", "-w", "\n%{http_code}",
             f"{API_URL}/data/{path}"],
            input=f'header = "x-api-key: {_api_key()}"\n', capture_output=True, text=True)
        body, _, status = done.stdout.rpartition("\n")
        if done.returncode == 0 and status == "200":
            return body
        if status in ("400", "401", "403", "404"):
            raise RuntimeError(f"Sharadar refused {path}: {body[:200]}")
        time.sleep(2 * 2 ** min(attempt, 4))
    raise RuntimeError(f"Could not fetch {path}: HTTP {status} {body[:200]} {done.stderr[:200]}")


def _fetch(path):
    frame = pd.read_csv(io.StringIO(_get(f"{path}&limit={ROW_LIMIT}")), low_memory=False)
    if len(frame) >= ROW_LIMIT:
        raise RuntimeError(f"{path[:80]}: answer was cut off at {ROW_LIMIT} rows")
    return frame


def _save(frame, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    frame.to_parquet(partial)
    partial.replace(target)


def query(name, path):
    """Run a query once; later calls read the saved copy."""
    saved = DATA_DIR / f"{name}.parquet"
    if not saved.exists():
        _save(_fetch(path), saved)
    return pd.read_parquet(saved)


def _batches(tickers):
    """Split into comma-separated lists the API accepts."""
    batch = []
    for t in tickers:
        if len(batch) == MAX_TICKERS or len(",".join(batch + [t])) > TICKER_CHARS:
            yield ",".join(batch)
            batch = []
        batch.append(t)
    if batch:
        yield ",".join(batch)


def stock_prices(year, tickers, fields):
    """Daily prices for some stocks in one year. Only stocks not saved yet are downloaded."""
    saved = DATA_DIR / "prices" / f"{year}.parquet"
    have = pd.read_parquet(saved) if saved.exists() else pd.DataFrame(columns=fields.split(","))
    missing = sorted(set(tickers) - set(have["ticker"]))
    if missing:
        new = [_fetch(f"stocks?ticker={names}&from={year}-01-01&to={year}-12-31&fields={fields}")
               for names in _batches(missing)]
        # A stock without prices that year gets one blank row, so it is not asked for again.
        blank = sorted(set(missing) - set(pd.concat(new)["ticker"]))
        have = pd.concat([f for f in [have, *new, pd.DataFrame({"ticker": blank})] if len(f)])
        _save(have.reset_index(drop=True), saved)
    return have[have["ticker"].isin(tickers) & have["date"].notna()]


def stock_prices_many(wanted, fields):
    """wanted: {year: tickers}."""
    with ThreadPoolExecutor(PARALLEL) as pool:
        return pd.concat(pool.map(lambda y: stock_prices(y, wanted[y], fields), wanted))


def query_many(requests):
    """requests: [(name, path)]. Returns the tables in the same order."""
    with ThreadPoolExecutor(PARALLEL) as pool:
        return list(pool.map(lambda r: query(*r), requests))


def bulk(table):
    """Download a whole small table as a zip. The file host drops large files, so the price
    tables are queried instead."""
    saved = DATA_DIR / "raw" / f"{table}.csv.zip"
    if not saved.exists():
        # Ask for the link first, so the key is never sent to the file host.
        url = subprocess.run(
            ["curl", "-sS", "--fail", "-K", "-", "-o", "/dev/null", "-w", "%{redirect_url}",
             f"{API_URL}/data/{table}?years=full"],
            input=f'header = "x-api-key: {_api_key()}"\n',
            capture_output=True, text=True, check=True).stdout
        saved.parent.mkdir(parents=True, exist_ok=True)
        partial = saved.with_suffix(".part")
        subprocess.run(["curl", "-sS", "--fail", "--http1.1", "--retry", "3", "-o", str(partial),
                        url], check=True)
        partial.replace(saved)
    return pd.read_csv(saved, low_memory=False)
