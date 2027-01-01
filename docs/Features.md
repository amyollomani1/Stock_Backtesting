
Need:

I want to back test different strategies for trading on the stock market and compare to the preformance of the s and p
Each strategy is the same in that I wil go all in on the chosen stock for the preseent year. 
Say for example moderna was highest preformer in 2015. I'll sell everything in portoflio and use th emoney to invest in Moderna 2016. Say in 2016 Tesla is highest. then on Jan 1st I'll sell my entire portfolio and buy Tesla.

Multiple trials. One with going all in on top preforme from previous year, than another trial of the top 2 preformers, etc.
Money split evenly across N stocks

Top N: Strategy A:
First year: $20000 for top N stocks, then $2000 a month to s and p. Sell everything Dec 31st, then put proceseeds to buying top N stocks Janurary 1st, then for this year keep putting $2000 a month to s and P

Just s and p index fund: Strategy B:
start with: $20000 in s and P, then $2000 a month to s and p, hold.  

Assumptions / Rules
1. Within Personal Brokerage Account (tax rate applies)
    - Strategy A: Taxes short term
    - Strategy B: Taxes on Dividends
    - Both taxed at the end (sell everything at end of test)

    - Short-Term Capital Gains (held ≤ 1 year) - 25.07% (deposits July onward at 28.805%)
    - Dividends (Non-Qualified) - 28.805%
    - Dividends (Qualified) - 21.805%
    - Long-Term Capital Gains - 18.07%

2. If same stock is two years in a row, no need to sell, although may need to redistribute to other N stocks to ensure they're equal
3. Reinvest dividends into the same stock that paid them
4. Main test start 1998. Although there can be a setting to adjust start year

Strategy #1 - Top N preformers of S and P

Multiple trials. One with going all in on top preforme from previous year, than another trial of the top 2 preformers, etc.

Strategy #2 - Top N Company valuations of S and P

Strategy #3a - Top N Preformers in US market
- Condition: Company value of at least $1 billion

Strategy #3b -Top N Preformers in US market
- Condition:  Company value of at least .3 billion

Strategy #4 - Top N Company valuations in US Market


Output: perhaps just an output file that has charts showing the comparisons
- Have one chart without taking into account taxes and another that does
- /Users/Dev/Stock_Backtesting/output/report.html
Data Source / Cleaning : 
    - Daily open and close prices, with splits and dividends listed separately
    - Company valuations on past dates
    - Past S&P 500 membership
    - A way to separate US common stocks from ETFs and foreign companies

Metrics: annualized return, volatility, worst drop, and how often each trial beat the S&P.

survivorship-bias-free historical equity dataset with point-in-time fundamentals and corporate actions.





