# vigilant-bat

Daily NSE price data, EWMA volatility / EWMAC trend signals, per-ticker snapshots, and a Streamlit chart viewer.

## Setup

```sh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

For Kite (optional): `cp config.example.json config.json` and fill in your API key and secret. `config.json` is git-ignored.

## Scripts

| Script | What it does |
|---|---|
| `yf_download.py INFY.NS TCS.NS ^NSEI` | Full daily history from Yahoo Finance; the CSV holds only `date`, `adj_close`, `ewma_vol_daily`, `ewma_vol_annual` and `forecast_combined`. The forecast is built from intermediate EWMAC forecasts that are not saved (scaled = norm × forecast scalar: 4.10 for 16/64, 2.79 for 32/128, 1.91 for 64/256, capped at ±20), and `forecast_combined` = (0.42 × 16/64 + 0.16 × 32/128 + 0.42 × 64/256 scaled) × FDM 1.099 → `data/<TICKER>_<stamp>.csv` (older files move to `data/archive/`). Options: `--lambda 0.94 --seed-n 30`. |
| `kite_download.py INFY TCS` | Daily OHLCV from Zerodha Kite → `data/` (needs `config.json`). |
| `snapshot.py` | One row per ticker from the latest `data/` files: price, `std_dev` (1-day, INR), `daily_vol_pct`, `forecast_combined`, plus live Yahoo `bid`/`ask`/`quote_time` → `snapshots/snapshot_<stamp>.csv`. Run after 15:30 IST for closing quotes. |
| `streamlit run app.py` | Line charts for the downloaded tickers. |

Tickers to track are listed in `watchlist_tickers.md`.

## Data

`data/` and `snapshots/` are generated and git-ignored; rebuild them with the scripts above.
