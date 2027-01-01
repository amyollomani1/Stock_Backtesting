"""Simulate Strategy A (top N stocks plus monthly S&P deposits) and Strategy B (S&P only).

All share counts and prices are split-adjusted. Purchases use the open, sales use the close.
Dividends are taxed when paid and the rest buys more of the same security at that day's close.
Spun-off shares are treated as swapped for more of the parent, without tax, because most
spinoffs are tax-free.
"""
from dataclasses import dataclass, field

import numpy as np

from .config import NO_TAX, SPY, Settings
from .taxes import LONG, SHORT, SHORT_6M, capital_gains_tax, holding_type


@dataclass
class Security:
    """Daily prices lined up with the market calendar; NaN on days without a trade."""
    open: np.ndarray
    close: np.ndarray
    payouts: dict = field(default_factory=dict)    # day index -> (cash dividend, spinoff value)
    last: int = 10 ** 9                            # final day index with a price
    final_value: float = None                      # per share when it stops trading
    final_note: str = ""


@dataclass
class Lot:
    shares: float
    cost: float                                    # total paid, including trading cost
    bought: int


@dataclass
class Result:
    values: np.ndarray                             # account value at each close, after tax paid
    flows: np.ndarray                              # deposits at each open
    tax_paid: np.ndarray                           # all tax paid that day
    cap_tax_paid: np.ndarray                       # the part that is capital gains tax
    trades: list
    picks: dict                                    # year -> tickers bought or kept
    picks_return: dict                             # year -> return of the stock picks alone
    events: list


class Account:
    def __init__(self, market, settings):
        self.m, self.s = market, settings
        self.cash = 0.0
        self.lots = {}                             # ticker -> [Lot], oldest first
        self.gains = dict.fromkeys((SHORT_6M, SHORT, LONG), 0.0)
        self.carried = {SHORT: 0.0, LONG: 0.0}
        n = len(market.dates)
        self.values, self.flows = np.zeros(n), np.zeros(n)
        self.tax_paid, self.cap_tax_paid = np.zeros(n), np.zeros(n)
        self.trades, self.events = [], []

    def shares(self, ticker):
        return sum(l.shares for l in self.lots.get(ticker, ()))

    def buy(self, ticker, day, amount):
        """Spend `amount` at the open, trading cost included."""
        if amount <= 1e-9:
            return
        price = self.m.securities[ticker].open[day]
        shares = amount * (1 - self.s.cost) / price
        self.lots.setdefault(ticker, []).append(Lot(shares, amount, day))
        self.cash -= amount
        self.trades.append((day, "buy", ticker, shares, price, amount))

    def sell(self, ticker, day, shares=None, price=None, cost=None, gains=None):
        """Sell the oldest shares first. With `gains` given, only work out the effect."""
        dry, gains = gains is not None, self.gains if gains is None else gains
        price = self.m.securities[ticker].close[day] if price is None else price
        cost = self.s.cost if cost is None else cost
        lots = self.lots.get(ticker, [])
        left = self.shares(ticker) if shares is None else shares
        sold, proceeds, kept = 0.0, 0.0, []
        for lot in lots:
            take = min(lot.shares, left)
            if take > 0:
                part = take / lot.shares
                got = take * price * (1 - cost)
                kind = holding_type(self.m.dates[lot.bought], self.m.dates[day])
                gains[kind] += got - lot.cost * part
                proceeds, sold, left = proceeds + got, sold + take, left - take
                if part < 1 - 1e-12:
                    kept.append(Lot(lot.shares - take, lot.cost * (1 - part), lot.bought))
            else:
                kept.append(lot)
        if not dry:
            if kept:
                self.lots[ticker] = kept
            else:
                self.lots.pop(ticker, None)
            self.cash += proceeds
            if sold:
                self.trades.append((day, "sell", ticker, sold, price, proceeds))
        return proceeds

    def settle_gains_tax(self, day):
        tax, self.carried = capital_gains_tax(self.gains, self.carried, self.s.taxes)
        self.gains = dict.fromkeys(self.gains, 0.0)
        self.cash -= tax
        self.tax_paid[day] += tax
        self.cap_tax_paid[day] += tax

    def _payout(self, ticker, day, sale_day):
        """Reinvest a dividend after tax, and fold spun-off shares back into the parent."""
        sec = self.m.securities[ticker]
        dividend, spinoff = sec.payouts[day]
        price, rates, dates = self.m.filled(ticker)[day], self.s.taxes, self.m.dates
        net = 0.0
        for lot in self.lots[ticker]:
            if lot.bought >= day:                  # bought on the ex-date: no dividend
                continue
            gross = lot.shares * dividend
            held = (dates[sale_day] - dates[lot.bought]).days
            tax = gross * (rates.qualified if held > 60 else rates.nonqualified)
            self.tax_paid[day] += tax
            net += gross - tax
            lot.shares *= 1 + spinoff / price
        if net > 0:
            self.lots[ticker].append(Lot(net / price, net, day))

    def run_holding(self, ticker, start, end, sale_day):
        """Carry one holding from open of `start` to close of `end`; return its daily value."""
        sec = self.m.securities[ticker]
        value = np.zeros(end - start + 1)
        stop = min(end, sec.last)
        sale_day = min(sale_day, sec.last)
        at = start
        days = [d for d in sorted(sec.payouts) if start <= d <= stop]
        for day in days + [None]:
            until = stop + 1 if day is None else day
            value[at - start:until - start] = self.shares(ticker) * self.m.filled(ticker)[at:until]
            if day is not None:
                self._payout(ticker, day, sale_day)
                at = day
        if sec.last < end or (sec.last == end and sec.final_value is not None):
            final = sec.final_value if sec.final_value is not None else sec.close[sec.last]
            before = self.cash
            self.sell(ticker, stop, price=final, cost=0.0)
            got = self.cash - before
            value[stop - start:] = got
            self.events.append((stop, ticker, final, sec.final_note))
            return value, got
        return value, 0.0


def _deposit_days(market, start, end, settings, first_year):
    """First trading day of each month, without January of the first year."""
    days = [d for d in range(start, end + 1)
            if d == 0 or market.dates[d].month != market.dates[d - 1].month]
    return [d for d in days if not (first_year and market.dates[d].month == 1)]


def _run_spy(acc, start, end, deposits, sale_day):
    """Carry the S&P holding through the year, adding each deposit at the open."""
    value = np.zeros(end - start + 1)
    marks = [start] + [d for d in deposits if d > start] + [end + 1]
    for at, nxt in zip(marks, marks[1:]):
        if at in deposits:
            acc.flows[at] += acc.s.monthly
            acc.cash += acc.s.monthly
            acc.buy(SPY, at, acc.s.monthly)
        if acc.lots.get(SPY):
            value[at - start:nxt - start], _ = acc.run_holding(SPY, at, nxt - 1, sale_day)
    return value


def run_b(market, settings):
    acc = Account(market, settings)
    years = range(settings.start_year, settings.end_year + 1)
    final = market.year_days(settings.end_year)[1]
    for year in years:
        start, end = market.year_days(year)
        if year == settings.start_year:
            acc.flows[start] = acc.cash = settings.initial
            acc.buy(SPY, start, settings.initial)
        deposits = _deposit_days(market, start, end, settings, year == settings.start_year)
        acc.values[start:end + 1] = _run_spy(acc, start, end, deposits, final)
    acc.sell(SPY, final)
    acc.settle_gains_tax(final)
    acc.values[final] = acc.cash
    return _result(acc, market, settings, {}, {})


def _equal_share(acc, keep, day, closing):
    """Sell down to equal shares at the close, so that selling also covers the tax it causes."""
    close = {t: acc.m.filled(t)[day] for t in keep}
    value = {t: acc.shares(t) * close[t] for t in keep}

    def trims(target):
        return {t: max(value[t] - target, 0) / close[t] for t in keep}

    def total_after(target):
        gains, cash = dict(acc.gains), acc.cash
        for t, n in trims(target).items():
            if n > 0:
                cash += acc.sell(t, day, n, price=close[t], gains=gains)
        tax, _ = capital_gains_tax(gains, acc.carried, acc.s.taxes)
        return cash - tax + sum(min(value[t], target) for t in keep)

    low, high = 0.0, acc.cash + sum(value.values())
    for _ in range(60):                            # bisection: find target = total / N
        mid = (low + high) / 2
        low, high = (mid, high) if total_after(mid) / closing > mid else (low, mid)
    for t, n in trims(high).items():
        if n > 1e-9:
            acc.sell(t, day, n, price=close[t])


def _top_up(acc, targets, day):
    """Spend all cash at the open, lifting the smallest holdings to one common level."""
    worth = {t: acc.shares(t) * acc.m.securities[t].open[day] for t in targets}
    order = sorted(targets, key=worth.get)
    cash, level = acc.cash, 0.0
    for i, _ in enumerate(order, 1):
        level = (cash + sum(worth[t] for t in order[:i])) / i
        if i == len(order) or level <= worth[order[i]]:
            break
    for t in order:
        acc.buy(t, day, level - worth[t])


def run_a(market, settings, rankings, n):
    """rankings: {year bought: tickers, best first}."""
    acc = Account(market, settings)
    picks, picks_return = {}, {}
    for year in range(settings.start_year, settings.end_year + 1):
        start, end = market.year_days(year)
        first = year == settings.start_year
        if first:
            acc.flows[start] = acc.cash = settings.initial
        # Anything that did not open today cannot be bought, so the next one in line is used.
        targets = [t for t in rankings[year] if market.tradable(t, start)][:n]
        for t in [t for t in acc.lots if t not in targets]:   # kept pick that did not open
            acc.sell(t, start, price=market.filled(t)[start])
        _top_up(acc, targets, start)
        picks[year] = targets
        bought = sum(acc.shares(t) * market.securities[t].open[start] for t in targets)

        stocks = np.zeros(end - start + 1)
        for t in targets:
            value, _ = acc.run_holding(t, start, end, end)
            stocks += value
        picks_return[year] = stocks[-1] / bought - 1 if bought else 0.0
        deposits = _deposit_days(market, start, end, settings, first)
        spy = _run_spy(acc, start, end, deposits, end)
        acc.values[start:end + 1] = stocks + spy

        last = year == settings.end_year
        keep = [] if last else [t for t in rankings[year + 1][:n] if t in acc.lots]
        for t in [t for t in acc.lots if t not in keep]:
            acc.sell(t, end, price=market.filled(t)[end])
        if keep:
            _equal_share(acc, keep, end, n)
        acc.settle_gains_tax(end)
        acc.values[end] = acc.cash + sum(acc.shares(t) * market.filled(t)[end] for t in acc.lots)
    return _result(acc, market, settings, picks, picks_return)


def holding_return(market, ticker, year):
    """Return of one stock bought at the year's first open and held to its last close, with dividends
    reinvested, before tax and trading costs. None if it could not be bought that day."""
    start, end = market.year_days(year)
    if not market.tradable(ticker, start):
        return None
    acc = Account(market, Settings(cost=0.0, taxes=NO_TAX))
    acc.buy(ticker, start, 1.0)
    value, _ = acc.run_holding(ticker, start, end, end)
    return value[-1] - 1


def _result(acc, market, settings, picks, picks_return):
    a = market.year_days(settings.start_year)[0]
    b = market.year_days(settings.end_year)[1] + 1
    return Result(acc.values[a:b], acc.flows[a:b], acc.tax_paid[a:b], acc.cap_tax_paid[a:b],
                  acc.trades, picks, picks_return, acc.events)
