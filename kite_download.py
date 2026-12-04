#!/usr/bin/env python3
"""Download daily OHLCV data for NSE tickers from Zerodha Kite.

Usage: python kite_download.py INFY TCS RELIANCE
Config: ./config.json -> {"api_key": "...", "api_secret": "...", "access_token": "..."}
"""
import csv
import json
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from kiteconnect import KiteConnect
from kiteconnect.exceptions import TokenException

CONFIG_PATH = Path("config.json")
DATA_DIR = Path("data")
ARCHIVE_DIR = DATA_DIR / "archive"
EXCHANGE = "NSE"
START_DATE = date(1994, 11, 3)   # NSE equity segment start
CHUNK_DAYS = 2000                # Kite limit for "day" interval per request
REQUEST_DELAY = 0.35             # Kite historical limit: 3 requests/second


def load_config():
    with CONFIG_PATH.open() as f:
        return json.load(f)


def save_config(cfg):
    with CONFIG_PATH.open("w") as f:
        json.dump(cfg, f, indent=2)


def connect():
    cfg = load_config()
    kite = KiteConnect(api_key=cfg["api_key"])
    token = cfg.get("access_token")
    if token:
        kite.set_access_token(token)
        try:
            kite.profile()
            return kite
        except TokenException:
            pass
    print("Access token is not valid. Log in at:")
    print(kite.login_url())
    request_token = input("Paste request_token: ").strip()
    session = kite.generate_session(request_token, api_secret=cfg["api_secret"])
    cfg["access_token"] = session["access_token"]
    save_config(cfg)
    kite.set_access_token(cfg["access_token"])
    return kite


def instrument_tokens(kite):
    return {i["tradingsymbol"]: i["instrument_token"] for i in kite.instruments(EXCHANGE)}


def fetch_all(kite, token):
    rows = []
    start = START_DATE
    today = date.today()
    while start <= today:
        end = min(start + timedelta(days=CHUNK_DAYS - 1), today)
        rows.extend(kite.historical_data(token, start, end, "day"))
        start = end + timedelta(days=1)
        time.sleep(REQUEST_DELAY)
    return rows


def archive_old(ticker):
    pattern = re.compile(rf"^{re.escape(ticker)}_\d{{8}}_\d{{6}}\.csv$")
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    for f in DATA_DIR.iterdir():
        if f.is_file() and pattern.match(f.name):
            f.replace(ARCHIVE_DIR / f.name)


def save_csv(ticker, rows):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = DATA_DIR / f"{ticker}_{stamp}.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "open", "high", "low", "close", "volume"])
        for r in rows:
            w.writerow([r["date"].strftime("%Y-%m-%d"), r["open"], r["high"],
                        r["low"], r["close"], r["volume"]])
    return path


def main():
    tickers = [t.upper() for t in sys.argv[1:]]
    if not tickers:
        sys.exit("Usage: python kite_download.py TICKER [TICKER ...]")
    DATA_DIR.mkdir(exist_ok=True)
    kite = connect()
    tokens = instrument_tokens(kite)
    for ticker in tickers:
        if ticker not in tokens:
            print(f"{ticker}: not found on {EXCHANGE}, skipped")
            continue
        rows = fetch_all(kite, tokens[ticker])
        if not rows:
            print(f"{ticker}: no data, skipped")
            continue
        archive_old(ticker)
        path = save_csv(ticker, rows)
        print(f"{ticker}: {len(rows)} rows, {rows[0]['date']:%Y-%m-%d} to "
              f"{rows[-1]['date']:%Y-%m-%d} -> {path}")


if __name__ == "__main__":
    main()
