"""Capital gains tax for one account, including losses carried into later years."""
import datetime as dt

SHORT_6M, SHORT, LONG = "short_6m", "short", "long"


def _add_months(day, months):
    month = day.month - 1 + months
    year, month = day.year + month // 12, month % 12 + 1
    for last in (day.day, 30, 29, 28):
        try:
            return dt.date(year, month, min(day.day, last))
        except ValueError:
            continue


def holding_type(bought, sold):
    if sold > _add_months(bought, 12):
        return LONG
    return SHORT if sold > _add_months(bought, 6) else SHORT_6M


def _offset(gains, a, b):
    """Let a loss in one bucket cancel a gain in the other."""
    if gains[a] * gains[b] < 0:
        used = min(abs(gains[a]), abs(gains[b]))
        gains[a] += used if gains[a] < 0 else -used
        gains[b] += used if gains[b] < 0 else -used


def capital_gains_tax(gains, carried, rates):
    """Tax for a year.

    gains: {SHORT_6M, SHORT, LONG: net gain}. carried: {SHORT, LONG: loss <= 0} from earlier years.
    Returns (tax, losses to carry forward). Short-term losses cancel short-term gains first, then
    long-term ones, and the other way round.
    """
    g = {k: gains.get(k, 0.0) for k in (SHORT_6M, SHORT, LONG)}
    _offset(g, SHORT_6M, SHORT)
    g["carried"] = carried.get(SHORT, 0.0)
    _offset(g, "carried", SHORT_6M)
    _offset(g, "carried", SHORT)
    g[LONG] += carried.get(LONG, 0.0)
    for short in ("carried", SHORT_6M, SHORT):
        _offset(g, short, LONG)
    tax = (max(g[SHORT_6M], 0) * rates.short_6m + max(g[SHORT], 0) * rates.short
           + max(g[LONG], 0) * rates.long)
    left = {SHORT: min(g[SHORT_6M], 0) + min(g[SHORT], 0) + g["carried"], LONG: min(g[LONG], 0)}
    return tax, left
