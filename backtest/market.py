"""The prices the engine reads, lined up on one trading calendar."""
import numpy as np


class Market:
    def __init__(self, dates, securities):
        self.dates = list(dates)                   # datetime.date, one per trading day
        self.securities = securities               # ticker -> engine.Security
        self._filled, self._years = {}, {}
        for i, d in enumerate(self.dates):
            first, _ = self._years.get(d.year, (i, i))
            self._years[d.year] = (first, i)

    def year_days(self, year):
        """Index of the first and last trading day of a year."""
        return self._years[year]

    def filled(self, ticker):
        """Closing prices, with the previous close used on days without a trade."""
        if ticker not in self._filled:
            close = self.securities[ticker].close
            at = np.where(np.isnan(close), 0, np.arange(len(close)))
            self._filled[ticker] = close[np.maximum.accumulate(at)]
        return self._filled[ticker]

    def tradable(self, ticker, day):
        sec = self.securities.get(ticker)
        return sec is not None and sec.last >= day and sec.open[day] > 0 and sec.close[day] > 0
