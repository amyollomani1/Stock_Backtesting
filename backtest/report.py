"""Write the results as one HTML file that opens without a network connection."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .config import N_VALUES
from .engine import holding_return
from .pickers import PICKERS

TEMPLATE = Path(__file__).with_name("report_template.html")
SUSPICIOUS_MOVE = 2.0


def monthly_curve(result, dates):
    """Account value at each month end."""
    last = [i for i in range(len(dates)) if i + 1 == len(dates) or dates[i].month != dates[i + 1].month]
    return [round(float(result.values[i])) for i in last]


def _clean(x):
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return None if np.isnan(x) else round(float(x), 5)
    return x.item() if isinstance(x, np.generic) else x


def suspicious_moves(data):
    """One-day price moves above 200% in the stocks that were loaded."""
    p = data.prices.sort_values(["ticker", "date"], ignore_index=True)
    move = p.groupby("ticker")["close"].pct_change()
    near = p.groupby("ticker")["date"].shift().str[:4].astype("float").sub(
        p["date"].str[:4].astype(int)).abs() <= 1                # skip gaps between loaded years
    rows = p[(move > SUSPICIOUS_MOVE) & near & (p["close"] > 0)].assign(move=move)
    return [[r.date, r.ticker, r.move] for r in rows.sort_values("date").itertuples()]


def top_picks(data, market):
    """{picker: {year bought: [[ticker, name, return or value used to rank, return while held], ...]}}."""
    out = {}
    for p in PICKERS:
        out[p.key] = {}
        for year, tickers in data.rankings[p.key].items():
            snap = data.snapshots[year - 1].set_index("ticker")
            out[p.key][year] = [[t, snap.at[t, "name"], snap.at[t, p.rank_by],
                                  holding_return(market, t, year)] for t in tickers[:10]]
    return out


def write_report(path, periods, data, market, settings):
    payload = {
        "pickers": [{"key": p.key, "label": p.label, "rank": p.rank_by} for p in PICKERS],
        "n": N_VALUES, "periods": periods, "top": top_picks(data, market), "checks": data.checks,
        "suspicious": suspicious_moves(data), "cost": settings.cost,
        "initial": settings.initial, "monthly": settings.monthly, "last_day": data.calendar[-1]}
    text = json.dumps(_clean(payload), separators=(",", ":")).replace("</", "<\\/")
    path.write_text(TEMPLATE.read_text().replace("/*DATA*/null", text))
    return path
