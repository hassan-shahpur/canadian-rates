"""Canadian rates project: build the GoC yield curve and stress bond prices.

Usage:
    .venv/bin/python run.py                 # latest data (cached for 12h)
    .venv/bin/python run.py --refresh       # force a fresh download
    .venv/bin/python run.py --date 2024-06-03
"""
from __future__ import annotations

import argparse
import webbrowser
from pathlib import Path

import numpy as np
import pandas as pd

from canrates import boc, charts
from canrates.bonds import benchmark_bonds
from canrates.curve import YieldCurve
from canrates.dashboard import write_dashboard
from canrates.scenarios import SCENARIOS, run_scenarios

OUT = Path(__file__).resolve().parent / "output"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", help="Curve date (YYYY-MM-DD); default is the latest available")
    ap.add_argument("--refresh", action="store_true", help="Re-download data from the Bank of Canada")
    ap.add_argument("--open", action="store_true", help="Open the dashboard in a browser when done")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    pd.set_option("display.width", 160)

    yields = boc.load_yields(refresh=args.refresh)
    asof = pd.Timestamp(args.date) if args.date else yields.index[-1]

    curves = {}
    for label, offset in [("Latest", None), ("1 month ago", pd.DateOffset(months=1)),
                          ("6 months ago", pd.DateOffset(months=6)), ("1 year ago", pd.DateOffset(years=1)),
                          ("2 years ago", pd.DateOffset(years=2))]:
        try:
            row = boc.row_on_or_before(yields, asof - offset if offset else asof)
        except ValueError:
            continue
        curves[label] = YieldCurve.from_boc_quotes(row.to_dict(), row.name)
    curve = curves["Latest"]

    # ---- 1. The curve ----
    print(f"\nGovernment of Canada curve, {curve.date:%Y-%m-%d}")
    tenors = [0.25, 0.5, 1, 2, 3, 5, 7, 10, 20, 30]
    table = pd.DataFrame({
        "tenor_yrs": tenors,
        "par_yield_%": [curve.par_yield(t) * 100 for t in tenors],
        "zero_rate_%": curve.zero(tenors) * 100,
        "forward_%": curve.forward(tenors) * 100,
        "discount_factor": curve.df(tenors),
    })
    print(table.round(4).to_string(index=False))
    grid = np.arange(1, 361) / 12
    pd.DataFrame({"tenor_yrs": grid, "zero_rate_%": curve.zero(grid) * 100,
                  "forward_%": curve.forward(grid) * 100, "discount_factor": curve.df(grid)}
                 ).to_csv(OUT / "curve.csv", index=False)

    # ---- 2. Bonds and their risk ----
    bonds = benchmark_bonds(curve)
    risk = []
    for b in bonds:
        p = b.price(curve)
        y = b.ytm(p)
        row = {"bond": b.name, "price": p, "ytm_%": y * 100, "mod_duration": b.modified_duration(y),
               "convexity": b.convexity(y), "dv01": b.dv01(y)}
        row.update({f"krd_{k}": v for k, v in b.key_rate_durations(curve).items()})
        risk.append(row)
    risk = pd.DataFrame(risk)
    risk.to_csv(OUT / "bond_risk.csv", index=False)
    print("\nBonds priced off the curve (per $100 face)")
    print(risk.round(3).to_string(index=False))

    # ---- 3. Rate-shift scenarios ----
    results = run_scenarios(curve, bonds)
    results.to_csv(OUT / "scenarios.csv", index=False)
    pivot = results.pivot(index="scenario", columns="bond", values="pct_change")
    pivot = pivot.loc[[s.name for s in SCENARIOS], [b.name for b in bonds]]
    print("\nPrice change (%) under each scenario")
    print(pivot.round(2).to_string())

    # ---- 4. Charts & dashboard ----
    charts.curve_chart(curve, OUT / "1_yield_curve.png")
    charts.history_curves_chart({k: curves[k] for k in ["Latest", "1 month ago", "1 year ago", "2 years ago"] if k in curves},
                                OUT / "2_curve_history.png")
    charts.spreads_chart(yields.loc[:asof], OUT / "3_curve_slope.png")
    charts.price_yield_chart(curve, bonds, OUT / "4_price_vs_shift.png")
    charts.scenario_heatmap(results, OUT / "5_scenario_heatmap.png")
    charts.krd_chart(curve, bonds, OUT / "6_key_rate_durations.png")
    dash = OUT / "dashboard.html"
    write_dashboard(curves, bonds, dash)
    print(f"\nWrote charts, CSVs and the interactive dashboard to {OUT}")
    if args.open:
        webbrowser.open(dash.as_uri())


if __name__ == "__main__":
    main()
