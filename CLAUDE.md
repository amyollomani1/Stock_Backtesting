# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

    .venv/bin/pip install -r requirements.txt
    .venv/bin/python -m pytest                                 # all tests, about 2 seconds
    .venv/bin/python -m pytest tests/test_engine.py -k trim    # one test
    .venv/bin/python main.py                                   # full report: 1999 on, plus last 20, 15, 10 and 5 years
    .venv/bin/python main.py --years 10                        # or --start-year 2007

`main.py` writes `output/report.html`. The first run downloads data into `data/`; later runs reuse it. Delete a
file there to fetch it again. `api/` is empty and has no agreed purpose.

## How the code fits together

`data.py` builds one snapshot per year (what was known on the ranking date), `pickers.py` ranks it, `engine.py`
simulates an account day by day with tax lots, `metrics.py` summarizes the result, and `report.py` puts it into
`report_template.html`. All settings are in `config.py`. Trials run twice, the second time with zero tax rates.

## Docs

- `docs/Features.md`: the user's own spec. It is the source of truth; if the plan disagrees, the spec wins.
- `docs/implementation-order.md`: the build plan, with assumptions, tax rules, planned module layout and a
  "done when" check per step. Update it when the spec changes.
- `docs/DesignDecisions.txt`: stack (Python, Pandas) and data source (Sharadar).

## What is being built

A backtest comparing two plans that deposit the same money on the same dates:

- **Strategy A:** $20,000 into the top N stocks, $2,000 a month into the S&P 500, then a yearly rebalance into
  the new top N.
- **Strategy B:** the same deposits, all into the S&P 500, never sold until the end of the test.

"Strategy #1-#4" in the spec are not alternatives to A and B. They are the five ways Strategy A picks stocks
(#1, #2, #3a, #3b, #4), called "pickers" in the plan. Each runs for seven values of N, before and after tax.

Rules that are easy to get wrong:

- Pickers may only use data available on the selection date, including index membership and company value.
- A stock picked two years in a row is kept and only trimmed or topped up, which affects its holding period and
  tax rate. S&P holdings in Strategy A are always sold at year end.
- Short-term gains have two rates, split at six months held.
- Return, volatility and drawdown must exclude the effect of deposits.

## Sharadar data

Docs: https://sharadar.com/llms.txt. This is the direct API (`https://api.sharadar.com/v1.0`), not Nasdaq Data
Link, so the `nasdaqdatalink` and `quandl` libraries do not work with its keys. The API key is in `.env`.

- **License:** hosted AI services may only receive limited excerpts. Never print or read a full table, a
  security's full history or a bulk file into the conversation; process data locally and look at summaries.
- The key has the Full History Bundle. Prices start on 1997-12-31 and `daily` on 1998-12-01, so 1998 is the first
  year that can be ranked and January 1999 the first purchase.
- Queries return at most 100,000 rows (default 10,000), and tables such as `daily` and `actions` default to the last
  year, so set `from` and `limit` explicitly. More than two requests at once runs into the rate limit (429).
- Bulk downloads of `stocks`, `daily` and `funds` are 0.3 to 0.9 GB, and the file host was slow and dropped the
  connection. Small tables are fine in bulk; query the large ones by date or ticker.
- Adjusted prices are rounded to 3 decimals, a large error for stocks with many later splits. `Dataset.precise`
  rebuilds the close from `closeunadj` and the splits. The open cannot be rebuilt and stays rounded.
- `daily` has company values only for a company's main share class.
- `daily.marketcap` is wrong, sometimes 50 times or more, for dates before a company's first SEC report if its stock split
  later. The snapshots treat those values as unknown.
- Limits per request: 30 tickers, 200 characters of tickers.
- In `stocks` and `funds`, `open` and `close` are adjusted for splits only; `closeadj` also includes dividends
  and spinoffs. Dividends are taxed separately here, so do not combine `closeadj` with dividends from `actions`.
- `daily.marketcap` is in millions of USD.
- SPY is in `funds`, not `stocks`.
- When a ticker is reused, the delisted company's ticker gets a number appended. `permaticker` is the stable ID,
  but each share class has its own, so it does not group GOOG with GOOGL.
- `actions` includes the cash and stock paid in acquisitions, for holdings bought out mid-year.
- On this Mac, Python's `urllib` failed to connect to the API with a `URLError`, while `curl` worked.
