import datetime as dt

import numpy as np
import pytest

from backtest.config import NO_TAX, Settings
from backtest.engine import run_a, run_b
from backtest.metrics import annualized, daily_returns, summarize, worst_drop, yearly_returns
from helpers import make_market, steps, weekdays


def test_flat_prices_with_deposits_show_zero_return():
    d = weekdays(2001, 2002)
    m = make_market(d, {"SPY": steps(d, {2001: 100, 2002: 100}), "X": steps(d, {2001: 7, 2002: 7})})
    s = Settings(start_year=2001, end_year=2002, cost=0.0, taxes=NO_TAX)
    for r in (run_b(m, s), run_a(m, s, {2001: ["X"], 2002: ["X"]}, 1)):
        out = summarize(r, d)
        assert out["annual_return"] == pytest.approx(0, abs=1e-9)
        assert out["volatility"] == pytest.approx(0, abs=1e-9)
        assert out["worst_drop"] == pytest.approx(0, abs=1e-9)
        assert out["final_value"] == pytest.approx(66_000) and out["tax_paid"] == 0


def test_deposit_does_not_hide_a_loss():
    r = daily_returns(np.array([100.0, 100.0]), np.array([100.0, 100.0]))
    assert r.tolist() == [0.0, -0.5]


def test_known_answers():
    r = np.array([.10, -.50, 1.0])
    assert worst_drop(r) == pytest.approx(-.5)
    assert annualized(np.array([.21, 0]), 2) == pytest.approx(.1)
    days = [dt.date(2001, 5, 1), dt.date(2001, 5, 2), dt.date(2002, 5, 1)]
    assert yearly_returns(r, days) == {2001: pytest.approx(-.45), 2002: pytest.approx(1.0)}


def test_share_of_years_ahead():
    d = weekdays(2001, 2002)
    m = make_market(d, {"SPY": steps(d, {2001: 100, 2002: 100}), "X": steps(d, {2001: 7, 2002: 7})})
    s = Settings(start_year=2001, end_year=2002, cost=0.0, taxes=NO_TAX)
    assert summarize(run_b(m, s), d, {2001: -.1, 2002: .1})["beat_sp"] == .5
