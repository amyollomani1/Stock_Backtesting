import pandas as pd

from backtest.pickers import PICKERS, rank

P = {p.key: p for p in PICKERS}
SNAP = pd.DataFrame(
    [("AAA", 1, True, True, True, 0.10, 5000), ("BBB", 2, True, True, True, 0.50, 3000),
     ("SML", 3, True, False, True, 2.00, 400), ("TNY", 4, True, False, True, 9.00, 100),
     ("FGN", 5, True, True, False, 0.90, 9000), ("NEW", 6, True, True, True, None, 7000),
     ("AAB", 1, False, True, True, 0.60, None), ("MID", 7, True, False, True, 1.00, 1000),
     ("UNK", 8, True, False, True, 5.00, None)],
    columns=["ticker", "company", "primary", "in_sp500", "us_common", "year_return", "marketcap"])


def test_each_picker():
    assert rank(SNAP, P["1"]) == ["FGN", "BBB", "AAA"]
    assert rank(SNAP, P["2"]) == ["FGN", "NEW", "AAA", "BBB"]
    assert rank(SNAP, P["3a"]) == ["MID", "BBB", "AAA"]
    assert rank(SNAP, P["3b"]) == ["SML", "MID", "BBB", "AAA"]
    assert rank(SNAP, P["4"]) == ["NEW", "AAA", "BBB", "MID", "SML", "TNY"]


def test_second_share_class_is_not_a_second_company():
    assert "AAB" not in rank(SNAP, P["1"])
