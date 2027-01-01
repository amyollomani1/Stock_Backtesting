"""The five ways Strategy A chooses stocks.

Every picker works from one snapshot: a table with one row per security, holding only what was
known on the selection date. Columns: ticker, company, primary, in_sp500, us_common,
year_return, marketcap (USD millions).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Picker:
    key: str
    label: str
    universe: str                    # "sp500" or "us"
    rank_by: str                     # "year_return" or "marketcap"
    min_marketcap: float = 0.0       # USD millions


PICKERS = (
    Picker("1", "#1 S&P 500, best performers", "sp500", "year_return"),
    Picker("2", "#2 S&P 500, largest companies", "sp500", "marketcap"),
    Picker("3a", "#3a US market, best performers, $1B+", "us", "year_return", 1000.0),
    Picker("3b", "#3b US market, best performers, $300M+", "us", "year_return", 300.0),
    Picker("4", "#4 US market, largest companies", "us", "marketcap"),
)


def rank(snapshot, picker):
    """Return tickers in order, best first, with one share class per company."""
    pool = snapshot[snapshot["in_sp500" if picker.universe == "sp500" else "us_common"]]
    pool = pool.dropna(subset=[picker.rank_by])
    if picker.min_marketcap:
        pool = pool[pool["marketcap"] >= picker.min_marketcap]
    pool = pool.sort_values(["primary", "ticker"], ascending=[False, True])
    pool = pool.drop_duplicates("company")
    pool = pool.sort_values([picker.rank_by, "ticker"], ascending=[False, True])
    return pool["ticker"].tolist()
