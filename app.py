"""Streamlit page: line charts for downloaded tickers.

Run: streamlit run app.py
"""
import re
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

DATA_DIR = Path(__file__).parent / "data"
FILE_RE = re.compile(r"^(.+)_(\d{8}_\d{6})\.csv$")
PRICE_COLS = ["open", "high", "low", "close", "adj_close"]
HIDDEN_COLS = {"volume"}
DEFAULT_ON = {"adj_close"}
PANEL_HEIGHT = 250


def latest_files():
    """Ticker -> path of its latest CSV in data/ (archive ignored)."""
    best = {}
    for f in DATA_DIR.glob("*.csv"):
        m = FILE_RE.match(f.name)
        if m:
            ticker, stamp = m.groups()
            if ticker not in best or stamp > best[ticker][0]:
                best[ticker] = (stamp, f)
    return {t: best[t][1] for t in sorted(best)}


@st.cache_data
def load(path, mtime):
    return pd.read_csv(path, index_col="date", parse_dates=True)


def panel_of(col):
    """price columns -> 'price'; else text before first '_<digit>', else name without last '_' part."""
    if col in PRICE_COLS:
        return "price"
    m = re.match(r"^(.*?)_\d", col)
    if m:
        return m.group(1)
    return col.rsplit("_", 1)[0] if "_" in col else col


def main():
    st.set_page_config(page_title="vigilant-bat charts", layout="wide")
    files = latest_files()
    if not files:
        st.error(f"No CSV files in {DATA_DIR}")
        st.stop()

    tickers = st.sidebar.multiselect("Tickers", list(files))
    if not tickers:
        st.info("Select one or more tickers in the sidebar.")
        st.stop()
    dfs = {t: load(str(files[t]), files[t].stat().st_mtime) for t in tickers}

    lo = min(df.index.min() for df in dfs.values()).date()
    hi = max(df.index.max() for df in dfs.values()).date()
    dates = st.sidebar.date_input("Date range", (lo, hi), min_value=lo, max_value=hi)
    if len(dates) != 2:
        st.stop()
    start, end = pd.Timestamp(dates[0]), pd.Timestamp(dates[1])

    all_cols = []
    for df in dfs.values():
        all_cols += [c for c in df.columns if c not in HIDDEN_COLS and c not in all_cols]
    st.sidebar.subheader("Columns")
    checked = [c for c in all_cols if st.sidebar.checkbox(c, value=c in DEFAULT_ON)]
    if not checked:
        st.info("Select one or more columns in the sidebar.")
        st.stop()

    for t in tickers:
        df = dfs[t].loc[start:end]
        cols = [c for c in checked if c in df.columns]
        if df.empty or not cols:
            st.warning(f"{t}: no data for this selection")
            continue
        panels = list(dict.fromkeys(panel_of(c) for c in cols))
        fig = make_subplots(rows=len(panels), cols=1, shared_xaxes=True,
                            vertical_spacing=0.04, subplot_titles=panels)
        for c in cols:
            fig.add_trace(go.Scatter(x=df.index, y=df[c], name=c, mode="lines"),
                          row=panels.index(panel_of(c)) + 1, col=1)
        fig.update_layout(title=f"{t} ({files[t].name})", hovermode="x unified",
                          height=PANEL_HEIGHT * len(panels) + 100)
        st.plotly_chart(fig)


main()
