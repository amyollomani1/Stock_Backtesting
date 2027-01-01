import datetime as dt

import numpy as np

from backtest.engine import Security
from backtest.market import Market


def weekdays(first_year, last_year):
    day, out = dt.date(first_year, 1, 1), []
    while day.year <= last_year:
        if day.weekday() < 5:
            out.append(day)
        day += dt.timedelta(1)
    return out


def steps(dates, by_year):
    """A price that is flat inside each year: {year: price}."""
    return np.array([float(by_year[d.year]) for d in dates])


def make_market(dates, prices, **extra):
    """prices: {ticker: close array, or (open array, close array)}."""
    securities = {}
    for ticker, p in prices.items():
        o, c = p if isinstance(p, tuple) else (p, p)
        securities[ticker] = Security(o.copy(), c.copy(), **extra.get(ticker, {}))
    return Market(dates, securities)
