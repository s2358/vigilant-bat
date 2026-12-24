#!/usr/bin/env python3
"""Download daily data for NSE tickers from Yahoo Finance and write
date, adj_close, ewma_vol_daily, ewma_vol_annual, forecast_combined per ticker.

Usage: python yf_download.py INFY.NS TCS.NS ^NSEI [--lambda 0.94] [--seed-n 30]
"""
import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import yfinance as yf

DATA_DIR = Path("data")
ARCHIVE_DIR = DATA_DIR / "archive"
COLUMNS = {"Open": "open", "High": "high", "Low": "low", "Close": "close",
           "Adj Close": "adj_close", "Volume": "volume"}
EWMAC_SCALARS = {(16, 64): 4.10, (32, 128): 2.79, (64, 256): 1.91}  # (fast, slow) -> forecast scalar
FORECAST_CAP = 20  # scaled forecasts are clipped to [-FORECAST_CAP, +FORECAST_CAP]
EWMAC_WEIGHTS = {(16, 64): 0.42, (32, 128): 0.16, (64, 256): 0.42}  # (fast, slow) -> forecast weight
FDM = 1.099  # forecast diversification multiplier
# Columns written to the CSV (date is the index). Other columns are computed but not saved.
OUTPUT_COLUMNS = ["adj_close", "ewma_vol_daily", "ewma_vol_annual", "forecast_combined"]


def fetch_all(ticker):
    df = yf.Ticker(ticker).history(period="max", interval="1d",
                                            auto_adjust=False, actions=False)
    if df.empty:
        return df
    df = df[list(COLUMNS)].rename(columns=COLUMNS)
    df.index = df.index.strftime("%Y-%m-%d")
    df.index.name = "date"
    return df


def add_ewma_vol(df, lam, seed_n):
    """RiskMetrics EWMA (mean = 0), forecast form:
    var_t = lam * var_(t-1) + (1 - lam) * r_(t-1)^2, r = ln(adj_close_t / adj_close_(t-1)).
    Seed: var at row seed_n+1 = mean(r^2) of returns 1..seed_n. Earlier rows are empty."""
    r = np.log(df["adj_close"] / df["adj_close"].shift(1)).to_numpy()
    var = np.full(len(r), np.nan)
    if len(r) > seed_n + 1:
        var[seed_n + 1] = np.mean(r[1:seed_n + 1] ** 2)
        for t in range(seed_n + 2, len(r)):
            var[t] = lam * var[t - 1] + (1 - lam) * r[t - 1] ** 2
    daily = np.sqrt(var)
    df["ewma_vol_daily"] = daily
    df["ewma_vol_annual"] = daily * np.sqrt(252)
    return df


def add_ewmac(df):
    """EWMA crossover on adj_close, ewm(span=N, adjust=True).
    raw = EWMA_fast - EWMA_slow; norm = raw / (adj_close * ewma_vol_daily);
    scaled = norm * EWMAC_SCALARS[(fast, slow)], capped to [-FORECAST_CAP, +FORECAST_CAP].
    Rows 0 .. slow-1 are empty."""
    p = df["adj_close"]
    for (fast, slow), scalar in EWMAC_SCALARS.items():
        raw = p.ewm(span=fast, adjust=True).mean() - p.ewm(span=slow, adjust=True).mean()
        raw.iloc[:slow] = np.nan
        norm = raw / (p * df["ewma_vol_daily"])
        df[f"ewmac_{fast}_{slow}_raw"] = raw
        df[f"ewmac_{fast}_{slow}_norm"] = norm
        df[f"ewmac_{fast}_{slow}_scaled"] = (norm * scalar).clip(-FORECAST_CAP, FORECAST_CAP)
    return df


def add_combined_forecast(df):
    """forecast_combined = sum(EWMAC_WEIGHTS[pair] * ewmac_<pair>_scaled) * FDM.
    Empty on any row where one of the scaled forecasts is empty. Not capped."""
    weighted = sum(w * df[f"ewmac_{fast}_{slow}_scaled"]
                   for (fast, slow), w in EWMAC_WEIGHTS.items())
    df["forecast_combined"] = weighted * FDM
    return df


def archive_old(ticker):
    pattern = re.compile(rf"^{re.escape(ticker)}_\d{{8}}_\d{{6}}\.csv$")
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    for f in DATA_DIR.iterdir():
        if f.is_file() and pattern.match(f.name):
            f.replace(ARCHIVE_DIR / f.name)


def save_csv(ticker, df):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = DATA_DIR / f"{ticker}_{stamp}.csv"
    df[OUTPUT_COLUMNS].to_csv(path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tickers", nargs="+")
    ap.add_argument("--lambda", dest="lam", type=float, default=0.94)
    ap.add_argument("--seed-n", type=int, default=30)
    args = ap.parse_args()
    if not 0 < args.lam < 1:
        sys.exit("--lambda must be between 0 and 1")
    if args.seed_n < 1:
        sys.exit("--seed-n must be 1 or more")
    tickers = [t.upper() for t in args.tickers]
    DATA_DIR.mkdir(exist_ok=True)
    for ticker in tickers:
        df = fetch_all(ticker)
        if df.empty:
            print(f"{ticker}: no data on Yahoo, skipped")
            continue
        df = add_ewma_vol(df, args.lam, args.seed_n)
        df = add_ewmac(df)
        df = add_combined_forecast(df)
        archive_old(ticker)
        path = save_csv(ticker, df)
        print(f"{ticker}: {len(df)} rows, {df.index[0]} to {df.index[-1]} -> {path}")


if __name__ == "__main__":
    main()
