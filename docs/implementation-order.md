# Implementation order

Goal: test whether buying the top N stocks each year beats simply holding the S&P 500, with the same
money going in on the same dates.

## What is being compared

**Strategy A (top N stocks)**
1. First trading day of the first year: put $20,000 into the top N stocks, split evenly.
2. Each month after that: put $2,000 into the S&P 500.
3. Last trading day of the year: sell all S&P holdings and every stock that is not in the new top N.
   Stocks picked again are kept, and only trimmed if they are above an equal share.
4. First trading day of the next year: use the proceeds, after tax, to bring all N stocks to an equal
   share. Repeat.

**Strategy B (S&P only)**
- $20,000 into the S&P 500, then $2,000 a month into the S&P 500. Never sell.

Strategy A is run once for each way of picking stocks:

| Picker | Chooses from | Ranked by | Minimum company value |
|---|---|---|---|
| #1 | S&P 500 | Previous year's return | none |
| #2 | S&P 500 | Company value | none |
| #3a | US market | Previous year's return | $1 billion |
| #3b | US market | Previous year's return | $300 million |
| #4 | US market | Company value | none |

With N = 1, 2, 3, 5, 10, 20, 50, that is 5 pickers x 7 sizes = 35 trials, plus Strategy B.

## Assumptions (change these if they are wrong)
- The main test buys its first stocks in January 1999. Features.md says 1998, but the data starts on 1997-12-31
  and company values on 1998-12-01, so 1998 is the first year that can be ranked. The start year is a setting,
  and the full report also covers the last 20, 15, 10 and 5 years.
- Stocks are ranked at the close of the second-to-last trading day of the year, because the sales happen at the
  close of the last day and the final ranking would not be known in time.
- "Top performer" means total return, including dividends.
- Dividends are taxed when paid, and the rest buys more of the same stock at that day's close, without a cost.
- Spun-off shares are swapped for more of the parent, without tax.
- If a pick does not trade on the day it should be bought, the next one in the ranking is used.
- Monthly deposits happen on the first trading day of the month, starting in February of the first year.
  Later January deposits go to the S&P like any other month.
- Sales use the closing price; purchases and deposits use the opening price.
- "S&P 500" means a fund such as SPY, with dividends reinvested.
- US market means common stocks of US companies: no ETFs, no foreign companies. Foreign companies in the S&P 500
  can still be picked by #1 and #2.
- Multiple share classes (GOOG and GOOGL) count as one company.
- Return pickers skip stocks without a full previous year of prices.
- Trading cost of 0.1% per trade, adjustable.

## Taxes (regular US brokerage account)
- Rates, from Features.md and kept as settings:
  - Short-term gains, held 6 months or less: 28.805% (S&P deposits from July onward, sold December 31)
  - Short-term gains, held more than 6 months and up to 1 year: 25.07%
  - Long-term gains (held more than 1 year): 18.07%
  - Qualified dividends: 21.805%
  - Non-qualified dividends: 28.805%
- A dividend counts as qualified if the shares are held for more than 60 days around the payment;
  otherwise it is non-qualified. This is a simplified version of the IRS rule.
- **Strategy A:** pays tax each year on dividends and on whatever it sold. Most sales are short-term, but
  repeat picks kept for more than a year are taxed at the long-term rate when sold. The tax is taken out of
  the proceeds before buying the January picks.
- When only part of a holding is sold, the oldest shares are sold first.
- **Strategy B:** pays tax on dividends each year, and on gains only when sold.
- Losses offset gains of the same type first, then the other type; any left over carry forward to later years.
- For a fair final comparison, both strategies are sold and taxed at the end of the test.
- Simplifications: the same rates for all years; tax paid in January rather than April; no wash-sale rule (which can delay a loss when the same investment is rebought
  within 30 days); no $3,000 yearly deduction of losses against other income.

## Steps

### 1. Set up the project
- Create a virtual environment and `requirements.txt`: pandas, pyarrow, pytest.
- Check these install on Python 3.15; if one does not support it yet, use an older Python.
- Run `git init`. Ignore the virtual environment, `data/`, `output/` and any API key file.

Suggested layout:

    backtest/config.py      amounts, dates, N values, trading cost, tax rates
    backtest/sharadar.py    fetch from the API and keep each answer in data/
    backtest/data.py        yearly snapshots for the pickers, prices for the engine
    backtest/market.py      prices on one trading calendar
    backtest/pickers.py     #1, #2, #3a, #3b, #4
    backtest/engine.py      simulate Strategies A and B
    backtest/taxes.py       gains, losses carried forward, tax owed
    backtest/metrics.py     performance numbers
    backtest/report.py      HTML output, with report_template.html for the charts
    tests/
    main.py                 runs everything

**Done when:** `pytest` runs and `python main.py` starts.

### 2. Choose the data source
It must have, including for companies that no longer trade:
- Daily open and close prices, with splits and dividends listed separately (dividends are taxed on their own)
- Company value (market cap) on past dates
- Past S&P 500 membership
- Enough detail to separate US common stocks from ETFs and foreign companies

Chosen: Sharadar, Full History Bundle. All items above were confirmed.

**Done when:** a sample or trial confirms every item above.

### 3. Build the pickers
- Each picker takes a date and N, and returns N companies using only data available on that date.
- One ranking function covers all five; only the stock list, ranking and minimum value differ.

**Done when:** tests on made-up data return the expected picks, and changing later prices does not change
earlier picks.

### 4. Build the engine
- Simulate Strategies A and B as described above, recording daily value and every trade.
- Track the purchase date and cost of every holding, so gains can be taxed correctly.
- Run every trial twice: with taxes, and with all tax rates set to zero.
- If a stock stops trading mid-year, hold the proceeds as cash until January, and log it. Use the actual
  buyout or delisting value where the data has it.

**Done when:** a two-year example matches a calculation done by hand, A and B have identical deposits, and
tax tests cover a gain in each of the three holding periods, a loss, and a loss carried into the next year. A test
also covers a stock picked two years in a row: it is kept, and only the excess is sold.

### 5. Calculate the metrics
- Annualized return, volatility and worst drop, **with deposits removed**. Otherwise a $2,000 deposit looks
  like a gain and hides losses.
- Percentage of calendar years that beat Strategy B. Strategy B's final tax bill is left out of this, because it
  covers the gains of every year.
- Volatility and worst drop leave out capital gains tax, because a tax payment is not a market move.
- Final balance after taxes, total deposited, and total tax paid.
- Return of the stock picks alone. Strategy A always holds some S&P, which blurs how good the picks were.

**Done when:** each metric is tested against a known answer, including one with flat prices and monthly
deposits, which must show a 0% return.

### 6. Load the real data
- Download once and save to `data/`. Query only what is needed: every stock on the yearly ranking dates, and full
  prices only for stocks that rank near the top.
- Report missing data by year: S&P members without prices, stocks without a company value.
- Flag suspicious prices, such as one-day moves above 200%, for review.
- Apply minimum company values as of the selection date, never today's value.

**Done when:** the missing-data report has been reviewed and a few known picks look right.

### 7. Run the trials and create the report
`python main.py` runs all 35 trials plus Strategy B and writes `output/report.html` with:
- Two main charts of every trial vs. Strategy B: one before taxes, one after taxes
- Portfolio value over time, one chart per picker
- Yearly returns, worst drops, and return vs. risk by N
- #3a vs. #3b, to show how much depends on smaller companies
- The metrics table, and the stocks picked each year
- Known limitations: missing data, trading costs, tax simplifications

**Done when:** one command creates the full report from saved data.

### 8. Check whether the results hold up
- Repeat with different start years.
- Check the best years by hand: a huge gain can be a bad price or a missed split.
- Do not trust the single best trial. With 35 trials, some will win by luck.
- Be careful with small N: with N = 1, 20 years is only 20 picks.

Result (data to 2026-12-31): every pick's yearly return was checked against Sharadar's own adjusted prices. After
taxes, 11 of 35 trials beat Strategy B over 1999-2026. Picker #1 with N = 3 did best, but it trailed Strategy B over
1999-2012 and did all its winning after that.
