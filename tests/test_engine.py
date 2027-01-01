import numpy as np
import pytest

from backtest.config import NO_TAX, Settings, TaxRates
from backtest.engine import holding_return, run_a, run_b
from helpers import make_market, steps, weekdays

D = weekdays(2001, 2002)
S = Settings(start_year=2001, end_year=2002, cost=0.0)
FREE = Settings(start_year=2001, end_year=2002, cost=0.0, taxes=NO_TAX)
Y1_END = max(i for i, d in enumerate(D) if d.year == 2001)
LAST = len(D) - 1


def rising(first, second):
    """Opens the year at the first price and closes its last day at the second."""
    o = steps(D, {2001: first[0], 2002: second[0]})
    c = o.copy()
    c[Y1_END], c[LAST] = first[1], second[1]
    return o, c


def test_two_years_match_a_calculation_by_hand():
    """X doubles in 2001, Y gains 10% in 2002, the S&P stands still."""
    m = make_market(D, {"SPY": steps(D, {2001: 100, 2002: 100}),
                        "X": rising((10, 20), (20, 20)), "Y": rising((50, 50), (50, 55))})
    r = run_a(m, S, {2001: ["X"], 2002: ["Y"]}, 1)
    # 2001: 20,000 -> 40,000; tax 20,000 x 25.07% = 5,014; plus 11 deposits = 22,000
    first = 40_000 - 5_014 + 22_000
    assert r.values[Y1_END] == pytest.approx(first)
    # 2002: 56,986 x 1.1; tax on the gain; plus 12 deposits
    assert r.values[-1] == pytest.approx(first + first * .1 * (1 - .2507) + 24_000)
    assert r.picks_return == {2001: pytest.approx(1.0), 2002: pytest.approx(0.1)}


def test_same_deposits():
    m = make_market(D, {"SPY": steps(D, {2001: 100, 2002: 110}), "X": steps(D, {2001: 5, 2002: 6})})
    a, b = run_a(m, S, {2001: ["X"], 2002: ["X"]}, 1), run_b(m, S)
    assert (a.flows == b.flows).all()
    assert b.flows.sum() == 20_000 + 23 * 2_000
    assert b.flows[0] == 20_000 and all(x.day <= 4 for x, f in zip(D, b.flows) if f)


def test_repeat_pick_is_kept_and_only_the_excess_sold():
    """X doubles and Y stands still; X stays, Y is replaced by Z. No S&P growth."""
    m = make_market(D, {"SPY": steps(D, {2001: 100, 2002: 100}), "X": rising((10, 20), (20, 20)),
                        "Y": steps(D, {2001: 10, 2002: 10}), "Z": steps(D, {2001: 10, 2002: 10})})
    r = run_a(m, S, {2001: ["X", "Y"], 2002: ["X", "Z"]}, 2)
    end = [t for t in r.trades if t[0] == Y1_END and t[2] == "X"]
    # Wealth 20,000 + 10,000 + 22,000 = 52,000 before tax, so half is above X's 20,000: no sale.
    assert end == []
    jan = {t[2]: t[5] for t in r.trades if t[0] == Y1_END + 1 and t[2] in "XZ"}
    assert jan == {"X": pytest.approx(6_000), "Z": pytest.approx(26_000)}
    # X's first lot is now long-term: 10,000 gain at 18.07%. Nothing else gained.
    assert r.values[-1] == pytest.approx(52_000 + 24_000 - 10_000 * .1807)


def test_trim_covers_its_own_tax():
    """X grows tenfold, so it has to be trimmed to half of the wealth left after tax."""
    m = make_market(D, {"SPY": steps(D, {2001: 100, 2002: 100}), "X": rising((10, 100), (100, 100)),
                        "Y": steps(D, {2001: 10, 2002: 10}), "Z": steps(D, {2001: 10, 2002: 10})})
    r = run_a(m, S, {2001: ["X", "Y"], 2002: ["X", "Z"]}, 2)
    sold = next(t for t in r.trades if t[0] == Y1_END and t[2] == "X")[5]
    tax = sold * .9 * .2507
    wealth = 100_000 + 10_000 + 22_000 - tax
    assert 100_000 - sold == pytest.approx(wealth / 2)
    assert r.values[Y1_END] == pytest.approx(wealth)
    jan = [t for t in r.trades if t[0] == Y1_END + 1 and t[2] == "X"]
    assert sum(t[5] for t in jan) == pytest.approx(0, abs=.01)


def test_dividend_is_taxed_then_reinvested_in_the_same_stock():
    m = make_market(D, {"SPY": steps(D, {2001: 100, 2002: 100}), "X": steps(D, {2001: 10, 2002: 10})},
                    X={"payouts": {100: (1.0, 0.0)}})
    r = run_a(m, S, {2001: ["X"], 2002: ["X"]}, 1)
    assert r.values[100] - r.values[99] == pytest.approx(2_000 * (1 - .21805))
    assert r.tax_paid[100] == pytest.approx(2_000 * .21805)


def test_late_sp_dividend_is_non_qualified_in_a_but_qualified_in_b():
    day = next(i for i, d in enumerate(D) if d.month == 12 and d.day == 14)
    m = make_market(D, {"SPY": steps(D, {2001: 100, 2002: 100}), "X": steps(D, {2001: 1, 2002: 1})},
                    SPY={"payouts": {day: (1.0, 0.0)}})
    a, b = run_a(m, S, {2001: ["X"], 2002: ["X"]}, 1), run_b(m, S)
    # A sells on Dec 31: the November 1 deposit is held exactly 60 days, December's 28.
    assert a.tax_paid[day] == pytest.approx(20 * (9 * .21805 + 2 * .28805))
    assert b.tax_paid[day] == pytest.approx(420 * .21805)


def test_stock_bought_out_mid_year_becomes_cash_until_january():
    x = steps(D, {2001: 10, 2002: 10})
    x[120:] = np.nan
    m = make_market(D, {"SPY": steps(D, {2001: 100, 2002: 100}), "X": x,
                        "Y": steps(D, {2001: 10, 2002: 10})},
                    X={"last": 119, "final_value": 15.0, "final_note": "buyout"})
    r = run_a(m, FREE, {2001: ["X"], 2002: ["X", "Y"]}, 1)
    assert r.values[119] == r.values[120] - 0 == pytest.approx(30_000 + r.flows[1:121].sum())
    assert r.picks[2002] == ["Y"]
    assert r.events == [(119, "X", 15.0, "buyout")]


def test_spinoff_adds_value_without_tax():
    o, c = steps(D, {2001: 10, 2002: 10}), steps(D, {2001: 10, 2002: 10})
    o[50:], c[50:] = 6, 6
    m = make_market(D, {"SPY": steps(D, {2001: 100, 2002: 100}), "X": (o, c)},
                    X={"payouts": {50: (0.0, 4.0)}})
    r = run_a(m, S, {2001: ["X"], 2002: ["X"]}, 1)
    assert r.values[50] - r.flows[1:51].sum() == pytest.approx(20_000)
    assert r.tax_paid.sum() == pytest.approx(0, abs=.01)


def test_trading_cost():
    s = Settings(start_year=2001, end_year=2002, cost=.001, taxes=NO_TAX)
    m = make_market(D, {"SPY": steps(D, {2001: 100, 2002: 100})})
    assert run_b(m, s).values[-1] == pytest.approx(66_000 * .999 * .999)


def test_holding_return_matches_what_the_strategy_earned_on_the_pick():
    """A 10% dividend halfway and a buyout both count; a stock that does not open has no return."""
    flat = steps(D, {2001: 10, 2002: 10})
    unopened = flat.copy()
    unopened[0] = np.nan
    m = make_market(D, {"SPY": flat, "X": rising((10, 20), (20, 30)), "Paid": flat, "Gone": flat,
                        "Shut": unopened},
                    Paid={"payouts": {100: (1.0, 0.0)}},
                    Gone={"last": 119, "final_value": 15.0, "final_note": "buyout"})
    assert holding_return(m, "X", 2001) == pytest.approx(1.0)
    assert holding_return(m, "X", 2002) == pytest.approx(0.5)
    assert holding_return(m, "Paid", 2001) == pytest.approx(0.1)
    assert holding_return(m, "Gone", 2001) == pytest.approx(0.5)
    assert holding_return(m, "Shut", 2001) is None
    for t in ("X", "Paid", "Gone"):
        r = run_a(m, FREE, {2001: [t], 2002: ["SPY"]}, 1)
        assert holding_return(m, t, 2001) == pytest.approx(r.picks_return[2001])
