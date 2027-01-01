import datetime as dt

import pytest

from backtest.config import TaxRates
from backtest.taxes import LONG, SHORT, SHORT_6M, capital_gains_tax, holding_type

R = TaxRates()
NONE = {SHORT: 0.0, LONG: 0.0}


@pytest.mark.parametrize("bought, sold, kind", [
    (dt.date(2020, 7, 1), dt.date(2020, 12, 31), SHORT_6M),
    (dt.date(2020, 6, 1), dt.date(2020, 12, 31), SHORT),
    (dt.date(2020, 1, 2), dt.date(2020, 12, 31), SHORT),
    (dt.date(2020, 1, 2), dt.date(2021, 1, 2), SHORT),
    (dt.date(2020, 1, 2), dt.date(2021, 1, 3), LONG),
    (dt.date(2020, 8, 31), dt.date(2021, 2, 28), SHORT_6M),
    (dt.date(2020, 2, 29), dt.date(2021, 3, 1), LONG)])
def test_holding_type(bought, sold, kind):
    assert holding_type(bought, sold) == kind


@pytest.mark.parametrize("kind, rate", [(SHORT_6M, .28805), (SHORT, .2507), (LONG, .1807)])
def test_gain_in_each_period(kind, rate):
    tax, left = capital_gains_tax({kind: 1000}, NONE, R)
    assert tax == pytest.approx(1000 * rate) and left == NONE


def test_loss_is_carried_forward_and_used_next_year():
    tax, left = capital_gains_tax({SHORT: -500}, NONE, R)
    assert tax == 0 and left == {SHORT: -500, LONG: 0}
    tax, left = capital_gains_tax({SHORT: 800}, left, R)
    assert tax == pytest.approx(300 * .2507) and left == NONE


def test_loss_offsets_same_type_before_the_other():
    tax, left = capital_gains_tax({SHORT_6M: -100, SHORT: 60, LONG: 100}, NONE, R)
    assert tax == pytest.approx(60 * .1807) and left == NONE
    tax, left = capital_gains_tax({SHORT: 100, LONG: -150}, NONE, R)
    assert tax == 0 and left == {SHORT: 0, LONG: -50}
