"""Performance numbers, with the effect of deposits removed."""
import numpy as np

TRADING_DAYS = 252


def daily_returns(values, flows, add_back=None):
    """Return of each day. A deposit at the open counts as money that was there before the day."""
    before = np.concatenate([[0.0], values[:-1]]) + flows
    after = values if add_back is None else values + add_back
    return after / before - 1


def annualized(returns, years):
    return np.prod(1 + returns) ** (1 / years) - 1


def worst_drop(returns):
    level = np.concatenate([[1.0], np.cumprod(1 + returns)])
    return (level / np.maximum.accumulate(level) - 1).min()


def yearly_returns(returns, dates):
    years = np.array([d.year for d in dates])
    return {int(y): np.prod(1 + returns[years == y]) - 1 for y in np.unique(years)}


def summarize(result, dates, benchmark_years=None):
    """Annualized return counts all tax. Volatility and worst drop leave out the capital gains tax
    bill, because a tax payment is not a market move. Strategy B pays that tax once, on the last day,
    for every year of gains, so its yearly returns leave it out as well."""
    returns = daily_returns(result.values, result.flows)
    market_only = daily_returns(result.values, result.flows, result.cap_tax_paid)
    years = yearly_returns(returns if result.picks else market_only, dates)
    picks = list(result.picks_return.values())
    out = {
        "annual_return": annualized(returns, len(years)),
        "volatility": market_only.std(ddof=1) * np.sqrt(TRADING_DAYS),
        "worst_drop": worst_drop(market_only),
        "final_value": result.values[-1],
        "deposited": result.flows.sum(),
        "tax_paid": result.tax_paid.sum(),
        "picks_return": annualized(np.array(picks), len(picks)) if picks else None,
        "years": years,
    }
    if benchmark_years:
        out["beat_sp"] = np.mean([years[y] > benchmark_years[y] for y in years])
    return out
