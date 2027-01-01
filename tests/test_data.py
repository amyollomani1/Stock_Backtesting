import numpy as np
import pandas as pd
import pytest

from backtest import data as data_module
from backtest.data import Dataset
from backtest.pickers import PICKERS, rank

P = {p.key: p for p in PICKERS}
DAYS = ["1997-12-31", "1998-01-02", "1998-06-01", "1998-12-30", "1998-12-31", "1999-01-04",
        "1999-12-30", "1999-12-31"]
# Unadjusted closes. SPL splits 100 for 1 in 1999; DIV pays a 5.00 dividend in 1998.
RAW = {"SPL": [3, 3, 4, 6, 6, 6, .1, .1], "DIV": [10, 10, 10, 11, 11, 11, 11, 11],
       "OUT": [10, 10, 10, 30, 30, 30, 30, 30]}


@pytest.fixture
def build(monkeypatch):
    def make(raw=RAW):
        splits = pd.DataFrame([("1999-06-01", "split", "SPL", 100.0)],
                              columns=["date", "action", "ticker", "value"])
        rows = []
        for t, prices in raw.items():
            for d, p in zip(DAYS, prices):
                adjusted = round(p / 100, 3) if t == "SPL" and d < "1999-06-01" else p
                total = round(p / 1.5, 3) if t == "DIV" and d < "1998-06-01" else adjusted
                rows.append((t, d, adjusted, adjusted, total, p))
        prices = pd.DataFrame(rows, columns=["ticker", "date", "open", "close", "closeadj", "closeunadj"])
        tables = {
            "tickers": pd.DataFrame({
                "table": "stocks", "ticker": list(raw), "name": list(raw), "lastpricedate": DAYS[-1], "firstquarter": "1998-03-31",
                "category": "Domestic Common Stock", "location": ["Texas; U.S.A", None, "China"],
                "secfilings": [f"x?CIK=000{i}" for i in range(3)]}),
            "actions": pd.concat([splits, pd.DataFrame(
                [("1998-06-01", "dividend", "DIV", 5.0)], columns=splits.columns)]),
            "sp500": pd.DataFrame(
                [("1998-09-30", "historical", "SPL"), ("1998-09-30", "historical", "DIV"),
                 ("1998-12-15", "removed", "SPL"), ("1998-12-15", "added", "OUT"),
                 ("1998-12-31", "added", "SPL")], columns=["date", "action", "ticker"])}

        def query(name, path):
            if name == "spy":
                return pd.DataFrame({"date": DAYS, "open": 1.0, "close": 1.0, "closeunadj": 1.0})
            day = name.split("/")[1]
            if name.startswith("marketcap"):
                return pd.DataFrame({"ticker": list(raw), "marketcap": [500.0, 2000.0, 9000.0]})
            return prices[prices["date"] == day]

        monkeypatch.setattr(data_module, "bulk", tables.get)
        monkeypatch.setattr(data_module, "query", query)
        monkeypatch.setattr(data_module, "query_many", lambda rs: [query(*r) for r in rs])
        return Dataset(1999)
    return make


def test_returns_include_dividends_and_ignore_rounding(build):
    r = build().snapshots[1998].set_index("ticker")["year_return"]
    assert r["DIV"] == pytest.approx(.65, abs=.001)  # 10 to 11, times 1.5 for the dividend
    assert r["SPL"] == pytest.approx(1.0)           # 3 to 6, stored as 0.03 and 0.06


def test_membership_and_company_value_as_of_the_selection_date(build):
    d = build()
    assert d.members("1998-12-30") == {"DIV", "OUT"}
    assert d.rankings["1"][1999] == ["OUT", "DIV"]
    assert d.rankings["3a"][1999] == ["DIV"]        # SPL is too small and OUT is foreign
    assert d.rankings["3b"][1999] == ["SPL", "DIV"]


def test_later_prices_do_not_change_earlier_picks(build):
    before = build().rankings
    changed = {t: p[:4] + [p[3] * f] * 4 for (t, p), f in zip(RAW.items(), (50, .01, 7))}
    assert build(changed).rankings == before


def test_precise_price_undoes_rounding(build):
    d = build()
    got = d.precise("SPL", [DAYS[1], DAYS[7]], np.array([.033, .1]), np.array([3.3333, .1]))
    assert got == pytest.approx([.033333, .1])


def test_company_value_before_the_first_report_is_unknown(build, monkeypatch):
    d = build()
    d.info["first_report"] = ["1998-03-31", "1999-03-31", "1998-03-31"]
    caps = d._snapshot(1998).set_index("ticker")["marketcap"]
    assert caps["SPL"] == 500 and np.isnan(caps["DIV"])
