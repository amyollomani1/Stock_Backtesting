"""Turn Sharadar tables into yearly snapshots for the pickers and prices for the engine."""
import numpy as np
import pandas as pd

from .config import FIRST_START_YEAR, N_VALUES, SPY
from .engine import Security
from .market import Market
from .pickers import PICKERS, rank
from .sharadar import bulk, query, query_many, stock_prices_many

SPARE = 10              # extra ranks loaded, in case a pick no longer trades on the day it is bought
PRICE_FIELDS = "ticker,date,open,close,closeunadj"
DEAL_TOLERANCE = 0.25   # buyout terms further than this from the last price are not trusted


def _day(text):
    return pd.Timestamp(text).date()


class Dataset:
    def __init__(self, end_year):
        self.end_year = end_year
        spy = query("spy", f"funds?ticker={SPY}&from=1997-12-01&to={end_year}-12-31"
                           f"&fields={PRICE_FIELDS}").sort_values("date")
        self.calendar = spy["date"].tolist()                     # ISO strings, oldest first
        self.days = np.array(self.calendar)                      # the same, for fast lookups
        self.index = {d: i for i, d in enumerate(self.calendar)}
        self.by_year = {}
        for d in self.calendar:
            self.by_year.setdefault(int(d[:4]), []).append(d)
        self.spy = spy
        self._load_reference()
        self.snapshots, self.rankings, self.checks = {}, {}, []
        self._rank_all()

    # ---- reference tables -------------------------------------------------------------------

    def _load_reference(self):
        t = bulk("tickers")
        t = t[t["table"].isin(["stocks", "SEP"])].drop_duplicates("ticker").set_index("ticker")
        cik = t["secfilings"].str.extract(r"CIK=(\d+)")[0]
        category = t["category"].fillna("")
        location = t["location"].fillna("U.S.A")
        self.info = pd.DataFrame({
            "name": t["name"],
            # Share classes of one company have the same SEC number.
            "company": cik.fillna("ticker:" + t.index.to_series()),
            "primary": ~category.str.contains("Secondary"),
            "us_common": category.str.startswith("Domestic Common Stock")
                         & location.str.contains("U.S.A|Puerto Rico"),
            "first_report": t["firstquarter"],
            "last": t["lastpricedate"]})
        a = bulk("actions")
        a = a[a["date"] >= "1997-12-31"]
        self.split_rows = a[a["action"].isin(["split", "adrratiosplit"]) & (a["value"] > 0)]
        self.payout_rows = a[a["action"].isin(["dividend", "spinoffdividend"]) & (a["value"] > 0)]
        self.splits = self._by_ticker(self.split_rows)
        self.payouts = self._by_ticker(self.payout_rows)
        self.endings = self._by_ticker(a[a["action"].isin(
            ["acquisitioncash", "acquisitionstock", "acquisitionby", "mergerto",
             "bankruptcyliquidation", "regulatorydelisting", "voluntarydelisting"])])
        self.sp500 = bulk("sp500")

    @staticmethod
    def _by_ticker(actions):
        return {t: g for t, g in actions.groupby("ticker")}

    def members(self, day):
        """S&P 500 members on a date: the last quarterly list plus the changes since."""
        s = self.sp500
        lists = s[(s["action"] == "historical") & (s["date"] <= day)]
        start = lists["date"].max()
        members = set(lists.loc[lists["date"] == start, "ticker"])
        later = s[s["action"].isin(["added", "removed"]) & (s["date"] > start) & (s["date"] <= day)]
        for action, ticker in later.sort_values("date")[["action", "ticker"]].itertuples(index=False):
            (members.add if action == "added" else members.discard)(ticker)
        return members

    # ---- prices -----------------------------------------------------------------------------

    @staticmethod
    def _unrounded(close, unadjusted, factor):
        """Split-adjusted closes without rounding.

        Sharadar rounds adjusted prices to 3 decimals, which is a large error for a stock whose
        later splits push its early prices down to a few cents. Unadjusted price times the later
        splits gives the same number exactly; it is used when the two agree within rounding.
        """
        exact = unadjusted * factor
        agrees = np.abs(exact - close) <= 0.0006 + 0.002 * close + 0.0006 * factor
        return np.where(agrees, exact, close)

    def precise(self, ticker, dates, close, unadjusted):
        """Unrounded closes of one stock on many days."""
        splits = self.splits.get(ticker)
        factor = np.ones(len(close))
        if splits is not None:
            for date, ratio in zip(splits["date"], splits["value"]):
                factor[np.asarray(dates) < date] /= ratio
        return self._unrounded(close, unadjusted, factor)

    def _precise_on(self, day, rows):
        """Unrounded closes of many stocks on one day."""
        later = self.split_rows[self.split_rows["date"] > day].groupby("ticker")["value"].prod()
        factor = 1 / later.reindex(rows.index, fill_value=1.0)
        return pd.Series(self._unrounded(rows["close"], rows["closeunadj"], factor), rows.index)

    def _snapshot(self, year):
        """Everything known at the close on the second-to-last trading day of `year`.

        The final day itself is not used, because that is when the sales happen.
        """
        day, base = self.by_year[year][-2], self.by_year[year - 1][-1]
        now, before = (self._cross_section(d).set_index("ticker") for d in (day, base))
        caps = query(f"marketcap/{day}", f"daily?from={day}&to={day}&fields=ticker,date,marketcap")
        table = self.info.drop(columns=["last", "first_report"]).join(now[["close", "closeunadj", "closeadj"]], how="inner")
        table["marketcap"] = caps.drop_duplicates("ticker").set_index("ticker")["marketcap"]
        # Before a company's first SEC report, Sharadar's value mixes split-adjusted prices with
        # unadjusted share counts. UUUU shows $6.8 billion in 2010 instead of about $136 million.
        known = self.info["first_report"].reindex(table.index) <= day
        unreliable = int((table["marketcap"].notna() & ~known & table["us_common"]).sum())
        table["marketcap"] = table["marketcap"].where(known)
        both = table.index.intersection(before.index)
        now, before = now.loc[both], before.loc[both]
        p1, p0 = self._precise_on(day, now), self._precise_on(base, before)
        paid = self.payout_rows
        paid = paid[(paid["date"] > base) & (paid["date"] <= day)].groupby("ticker")["value"].sum()
        returns = ((p1 + paid.reindex(both, fill_value=0)) / p0 - 1).where(p0 > 0)
        # Sharadar's own total return, wherever rounding cannot matter.
        theirs = (now["closeadj"] / before["closeadj"] - 1).where(
            np.minimum(now["closeadj"], before["closeadj"]) >= 1)
        disagree = ((returns - theirs).abs() > 0.10 * (1 + theirs.abs())).sum()
        # Theirs also reinvests dividends and spinoffs, so it is the one to use where it is precise.
        table["year_return"] = theirs.fillna(returns)
        members = self.members(day)
        table["in_sp500"] = table.index.isin(members)
        self.checks.append({
            "year": year, "sp500_members": len(members),
            "sp500_without_price": len(members - set(table.index)),
            "sp500_without_full_year": int(table.loc[table.in_sp500, "year_return"].isna().sum()),
            "us_stocks": int(table.us_common.sum()),
            "us_without_company_value": int((table.us_common & table.primary
                                             & table.marketcap.isna()).sum()),
            "us_unreliable_value": unreliable,
            "sp500_without_company_value": int((table.in_sp500 & table.primary
                                                & table.marketcap.isna()).sum()),
            "us_without_full_year": int((table.us_common & table.year_return.isna()).sum()),
            "return_disagrees": int(disagree)})
        return table.rename_axis("ticker").reset_index()

    def _cross_section(self, day):
        return query(f"prices_on/{day}", f"stocks?from={day}&to={day}"
                                         "&fields=ticker,date,close,closeadj,closeunadj")

    def _rank_all(self):
        """rankings[picker key][year bought] = tickers, best first."""
        years = range(FIRST_START_YEAR - 1, self.end_year)
        wanted = {self.by_year[y][-2] for y in years} | {self.by_year[y - 1][-1] for y in years}
        query_many([(f"prices_on/{d}", f"stocks?from={d}&to={d}&fields=ticker,date,close,closeadj,"
                     "closeunadj") for d in sorted(wanted)]
                   + [(f"marketcap/{self.by_year[y][-2]}", f"daily?from={self.by_year[y][-2]}&to="
                       f"{self.by_year[y][-2]}&fields=ticker,date,marketcap") for y in years])
        self.rankings = {p.key: {} for p in PICKERS}
        for y in years:
            self.snapshots[y] = self._snapshot(y)
            for p in PICKERS:
                self.rankings[p.key][y + 1] = rank(self.snapshots[y], p)[:max(N_VALUES) + SPARE]

    # ---- what the engine needs --------------------------------------------------------------

    def market(self):
        """Prices for every stock any picker might buy, in the years it might be held."""
        wanted = {year: {t for r in self.rankings.values() for t in r[year]}
                  for year in range(FIRST_START_YEAR, self.end_year + 1)}
        prices = stock_prices_many(wanted, PRICE_FIELDS)
        prices = prices[prices["date"].isin(self.index)].drop_duplicates(["ticker", "date"])
        securities = {t: self._security(t, g) for t, g in prices.groupby("ticker")}
        securities[SPY] = self._security(SPY, self.spy)
        self.prices = prices
        return Market([_day(d) for d in self.calendar], securities)

    def _security(self, ticker, rows):
        rows = rows.sort_values("date")
        at = np.searchsorted(self.days, rows["date"].to_numpy(dtype=self.days.dtype))
        opens, closes = np.full((2, len(self.calendar)), np.nan)
        closes[at] = self.precise(ticker, rows["date"], rows["close"].to_numpy(float),
                                  rows["closeunadj"].to_numpy(float))
        opens[at] = rows["open"].to_numpy(float)
        payouts = {}
        for row in self.payouts.get(ticker, pd.DataFrame()).itertuples():
            day = np.searchsorted(self.days, row.date)
            if day < len(self.calendar):
                cash, spun = payouts.get(day, (0.0, 0.0))
                payouts[day] = ((cash + row.value, spun) if row.action == "dividend"
                                else (cash, spun + row.value))
        sec = Security(opens, closes, payouts)
        last = self.info["last"].get(ticker) if ticker != SPY else None
        if last is not None and last < self.calendar[-1]:
            sec.last = int(np.searchsorted(self.days, last, side="right")) - 1
            if at[-1] == sec.last:                 # only matters if the final year was loaded
                sec.final_value, sec.final_note = self._ending(ticker, last, closes[sec.last])
        return sec

    def _ending(self, ticker, last, close):
        """What a holder got per share when the stock stopped trading, and why it stopped."""
        rows = self.endings.get(ticker)
        if rows is None:
            return close, "stopped trading, last price used"
        rows = rows[(rows["date"] >= last)]
        kinds = set(rows["action"])
        cash = rows.loc[rows["action"] == "acquisitioncash", "value"].sum()
        stock = rows[rows["action"] == "acquisitionstock"]
        value = cash
        for deal in stock.itertuples():
            day = self._cross_section(last) if last in self.index else None
            price = None if day is None else day.set_index("ticker")["closeunadj"].get(deal.contraticker)
            if price is None:
                return close, "acquired, last price used"
            value += deal.value * price
        if value > 0:
            if abs(value / close - 1) <= DEAL_TOLERANCE:
                return value, "acquired, deal terms used"
            return close, "acquired, deal terms far from last price, last price used"
        if "bankruptcyliquidation" in kinds:
            return close, "bankruptcy or liquidation, last price used"
        if kinds & {"regulatorydelisting", "voluntarydelisting"}:
            return close, "delisted, last price used"
        return close, "acquired, last price used" if kinds else "stopped trading, last price used"
