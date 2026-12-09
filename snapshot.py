#!/usr/bin/env python3
"""Write one row per ticker: ticker, date, price, std_dev, daily_vol_pct, forecast_combined,
bid, ask, quote_time.

price   = adj_close of the last row of the latest data/<TICKER>_YYYYMMDD_HHMMSS.csv
std_dev = adj_close * ewma_vol_daily of that row (INR; empty if ewma_vol_daily is empty)
daily_vol_pct = ewma_vol_daily * 100 of that row (empty if ewma_vol_daily is empty)
forecast_combined = forecast_combined of that row (empty if the file predates that column;
           re-run yf_download.py to fill it)
bid, ask = Yahoo Finance quote fetched when this script runs (not historical);
           run after the 15:30 IST close to get closing bid/ask. Empty if Yahoo has none (e.g. indices).
quote_time = Yahoo regularMarketTime of that quote, IST.
Output: snapshots/snapshot_YYYYMMDD_HHMMSS.csv; earlier snapshots move to snapshots/archive/.

Usage: python snapshot.py
"""
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import yfinance as yf

BASE = Path(__file__).parent
DATA_DIR = BASE / "data"
OUT_DIR = BASE / "snapshots"
ARCHIVE_DIR = OUT_DIR / "archive"
FILE_RE = re.compile(r"^(.+)_(\d{8}_\d{6})\.csv$")
SNAP_RE = re.compile(r"^snapshot_\d{8}_\d{6}\.csv$")
# forecast_combined is optional: data files made before it existed give an empty value.
READ_COLS = {"date", "adj_close", "ewma_vol_daily", "forecast_combined"}


def latest_files():
    best = {}
    for f in DATA_DIR.glob("*.csv"):
        m = FILE_RE.match(f.name)
        if m:
            ticker, stamp = m.groups()
            if ticker not in best or stamp > best[ticker][0]:
                best[ticker] = (stamp, f)
    return {t: best[t][1] for t in sorted(best)}


def last_row(ticker, path):
    df = pd.read_csv(path, usecols=lambda c: c in READ_COLS)
    if missing := {"date", "adj_close", "ewma_vol_daily"} - set(df.columns):
        raise ValueError(f"missing columns {sorted(missing)}")
    r = df.iloc[-1]
    return {"ticker": ticker, "date": r["date"], "price": r["adj_close"],
            "std_dev": r["adj_close"] * r["ewma_vol_daily"],
            "daily_vol_pct": r["ewma_vol_daily"] * 100,
            "forecast_combined": r.get("forecast_combined")}


def quote(ticker):
    """Live bid/ask from Yahoo; zeros or missing values become empty."""
    try:
        info = yf.Ticker(ticker).info
    except Exception as e:
        print(f"{ticker}: quote failed ({e})")
        return {"bid": None, "ask": None, "quote_time": None}
    t = info.get("regularMarketTime")
    return {"bid": info.get("bid") or None, "ask": info.get("ask") or None,
            "quote_time": pd.Timestamp(t, unit="s", tz="UTC").tz_convert("Asia/Kolkata")
                            .strftime("%Y-%m-%d %H:%M:%S") if t else None}


def archive_old():
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    for f in OUT_DIR.iterdir():
        if f.is_file() and SNAP_RE.match(f.name):
            f.replace(ARCHIVE_DIR / f.name)


def main():
    files = latest_files()
    if not files:
        sys.exit(f"No CSV files in {DATA_DIR}")
    rows = []
    for ticker, path in files.items():
        try:
            rows.append(last_row(ticker, path) | quote(ticker))
        except (ValueError, IndexError) as e:
            print(f"{ticker}: {path.name} skipped ({e})")
    if not rows:
        sys.exit("No rows")
    OUT_DIR.mkdir(exist_ok=True)
    archive_old()
    out = OUT_DIR / f"snapshot_{datetime.now():%Y%m%d_%H%M%S}.csv"
    pd.DataFrame(rows).to_csv(out, index=False)
    print(f"{len(rows)} tickers -> {out}")


if __name__ == "__main__":
    main()
