"""Download Government of Canada yields from the Bank of Canada Valet API.

Two sources feed the curve:
  * Treasury bill yields (1M, 3M, 6M, 1Y): money-market yields, simple ACT/365.
  * Benchmark bond yields (2, 3, 5, 7, 10, long/~30Y): semi-annual bond yields.

Data are cached to data/boc_yields.csv so the project still runs offline.
"""
from __future__ import annotations

import datetime as dt
import time
from pathlib import Path

import pandas as pd
import requests

VALET = "https://www.bankofcanada.ca/valet/observations/{series}/json"

BILL_SERIES = {  # Treasury bills (secondary market)
    "V80691342": "1M",
    "V80691344": "3M",
    "V80691345": "6M",
    "V80691346": "1Y",
}
BOND_SERIES = {  # Benchmark GoC bonds
    "BD.CDN.2YR.DQ.YLD": "2Y",
    "BD.CDN.3YR.DQ.YLD": "3Y",
    "BD.CDN.5YR.DQ.YLD": "5Y",
    "BD.CDN.7YR.DQ.YLD": "7Y",
    "BD.CDN.10YR.DQ.YLD": "10Y",
    "BD.CDN.LONG.DQ.YLD": "30Y",
}
TENOR_ORDER = ["1M", "3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "30Y"]

CACHE = Path(__file__).resolve().parent.parent / "data" / "boc_yields.csv"
CACHE_MAX_AGE_HOURS = 12


def _fetch(series: dict[str, str], start: str) -> pd.DataFrame:
    url = VALET.format(series=",".join(series))
    r = requests.get(url, params={"start_date": start}, timeout=30)
    r.raise_for_status()
    rows = []
    for obs in r.json()["observations"]:
        row = {"date": obs["d"]}
        for code, label in series.items():
            v = obs.get(code, {}).get("v")
            row[label] = float(v) if v not in (None, "") else None
        rows.append(row)
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    return df.set_index("date").sort_index()


def download(years: int = 3) -> pd.DataFrame:
    start = (dt.date.today() - dt.timedelta(days=365 * years + 30)).isoformat()
    bonds = _fetch(BOND_SERIES, start).dropna(how="all")
    bills = _fetch(BILL_SERIES, start).dropna(how="all")
    # Bills are published less often than bonds: carry the latest bill
    # observation forward onto each bond date (up to 10 business days).
    bills = bills.reindex(bills.index.union(bonds.index)).ffill(limit=10)
    df = bonds.join(bills.reindex(bonds.index))
    return df[TENOR_ORDER].dropna()


def load_yields(refresh: bool = False, years: int = 3) -> pd.DataFrame:
    """Return a DataFrame of yields in percent, one row per date, one column per tenor."""
    fresh = CACHE.exists() and (time.time() - CACHE.stat().st_mtime) < CACHE_MAX_AGE_HOURS * 3600
    if fresh and not refresh:
        return pd.read_csv(CACHE, index_col="date", parse_dates=True)
    try:
        df = download(years)
        CACHE.parent.mkdir(exist_ok=True)
        df.to_csv(CACHE)
        print(f"Downloaded {len(df)} days of yields from the Bank of Canada.")
        return df
    except Exception as exc:  # network problems: fall back to the cache
        if CACHE.exists():
            print(f"Download failed ({exc}); using cached data in {CACHE.name}.")
            return pd.read_csv(CACHE, index_col="date", parse_dates=True)
        raise


def row_on_or_before(df: pd.DataFrame, when) -> pd.Series:
    """Latest available row on or before `when`."""
    sub = df.loc[: pd.Timestamp(when)]
    if sub.empty:
        raise ValueError(f"No data on or before {when}")
    return sub.iloc[-1]
