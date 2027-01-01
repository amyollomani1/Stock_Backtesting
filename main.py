"""Run every trial and write output/report.html.

    python main.py                     1999 to the last year in the settings, plus the last
                                       20, 15, 10 and 5 years
    python main.py --years 10          only the last 10 years
    python main.py --start-year 2007   a chosen first year
"""
import argparse
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

from backtest.config import FIRST_START_YEAR, LOOKBACKS, N_VALUES, NO_TAX, OUTPUT_DIR, Settings
from backtest.data import Dataset
from backtest.engine import run_a, run_b
from backtest.metrics import summarize
from backtest.pickers import PICKERS
from backtest.report import monthly_curve, write_report

_shared = {}


def _start_worker(market, rankings):
    _shared.update(market=market, rankings=rankings)


def run_period(settings):
    """All 35 trials and Strategy B for one period, with or without tax."""
    market, rankings = _shared["market"], _shared["rankings"]
    first = market.year_days(settings.start_year)[0]
    dates = market.dates[first:market.year_days(settings.end_year)[1] + 1]
    b = run_b(market, settings)
    b_summary = summarize(b, dates)
    out = {"B": {**b_summary, "curve": monthly_curve(b, dates)}}
    for picker in PICKERS:
        for n in N_VALUES:
            a = run_a(market, settings, rankings[picker.key], n)
            assert (a.flows == b.flows).all(), "A and B must deposit the same money"
            out[f"{picker.key}|{n}"] = {
                **summarize(a, dates, b_summary["years"]), "curve": monthly_curve(a, dates),
                "picks": a.picks, "picks_by_year": a.picks_return,
                "events": [(str(market.dates[d]), t, v, note) for d, t, v, note in a.events]}
    return out


def main():
    parser = argparse.ArgumentParser(description="Top-N stock strategies against the S&P 500")
    parser.add_argument("--start-year", type=int)
    parser.add_argument("--years", type=int, help="only the last YEARS years")
    parser.add_argument("--end-year", type=int, default=Settings.end_year)
    args = parser.parse_args()
    if args.start_year and args.years:
        parser.error("use --start-year or --years, not both")
    start = args.start_year or (args.end_year - args.years + 1 if args.years else FIRST_START_YEAR)
    if not FIRST_START_YEAR <= start < args.end_year:
        parser.error(f"the first year must be {FIRST_START_YEAR} or later, because the first stocks "
                     f"are picked from {FIRST_START_YEAR - 1} data, and before the end year")
    starts = [start]
    if not (args.start_year or args.years):
        starts += [args.end_year - n + 1 for n in LOOKBACKS if args.end_year - n + 1 > start]

    clock = time.time()
    data = Dataset(args.end_year)
    market = data.market()
    print(f"Data ready in {time.time() - clock:.0f}s, {len(market.securities):,} securities")
    base = Settings(start_year=start, end_year=args.end_year)
    jobs = [replace(base, start_year=s, taxes=t) for s in starts for t in (base.taxes, NO_TAX)]
    with ProcessPoolExecutor(min(len(jobs), 5), initializer=_start_worker,
                             initargs=(market, data.rankings)) as pool:
        results = list(pool.map(run_period, jobs))
    periods = [{"start": s, "end": args.end_year, "taxed": results[2 * i], "untaxed": results[2 * i + 1]}
               for i, s in enumerate(starts)]
    OUTPUT_DIR.mkdir(exist_ok=True)
    path = write_report(OUTPUT_DIR / "report.html", periods, data, market, base)
    print(f"Wrote {path} in {time.time() - clock:.0f}s")
    return periods, data


if __name__ == "__main__":
    main()
