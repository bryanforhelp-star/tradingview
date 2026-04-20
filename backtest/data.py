"""Data fetchers: Binance (BTC), CSV/parquet loader (anything)."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

BINANCE_KLINES = "https://api.binance.com/api/v3/klines"
BINANCE_SYMBOL_MAP = {"BTCUSD": "BTCUSDT"}
INTERVAL_MS = {"15m": 15 * 60 * 1000, "1h": 60 * 60 * 1000}


def _cache_path(symbol: str, interval: str) -> Path:
    return DATA_DIR / f"{symbol.upper()}_{interval}.parquet"


def _validate(df: pd.DataFrame, label: str) -> pd.DataFrame:
    required = {"open", "high", "low", "close"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"{label}: missing columns {missing}")
    if not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError(f"{label}: index must be DatetimeIndex, got {type(df.index)}")
    if df.index.tz is not None:
        df.index = df.index.tz_convert("UTC").tz_localize(None)
    dupes = df.index.duplicated()
    if dupes.any():
        df = df[~dupes]
    df = df.sort_index()
    return df


# ── Binance ──────────────────────────────────────────────────────────────

def fetch_binance(
    symbol: str,
    interval: str = "15m",
    start: datetime | None = None,
    end: datetime | None = None,
    limit_per_req: int = 1000,
) -> pd.DataFrame:
    mapped = BINANCE_SYMBOL_MAP.get(symbol.upper(), symbol.upper())
    ms = INTERVAL_MS.get(interval)
    if ms is None:
        raise ValueError(f"Unsupported interval {interval}")

    start_ms = int(start.timestamp() * 1000) if start else 0
    end_ms = int(end.timestamp() * 1000) if end else int(time.time() * 1000)

    rows: list[list] = []
    cursor = start_ms

    while cursor < end_ms:
        params = {
            "symbol": mapped,
            "interval": interval,
            "startTime": cursor,
            "endTime": end_ms,
            "limit": limit_per_req,
        }
        resp = requests.get(BINANCE_KLINES, params=params, timeout=30)
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        rows.extend(batch)
        cursor = batch[-1][6] + 1  # close_time + 1ms
        if len(batch) < limit_per_req:
            break
        time.sleep(0.1)

    if not rows:
        raise RuntimeError(f"No data returned from Binance for {mapped} {interval}")

    df = pd.DataFrame(rows, columns=[
        "open_time", "open", "high", "low", "close", "volume",
        "close_time", "quote_vol", "trades", "taker_buy_base",
        "taker_buy_quote", "ignore",
    ])
    df.index = pd.to_datetime(df["open_time"], unit="ms")
    df.index.name = "datetime"
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = df[col].astype(float)
    df = df[["open", "high", "low", "close", "volume"]]
    return _validate(df, f"Binance {mapped}")


# ── CSV / Parquet loader ────────────────────────────────────────────────

def load_csv(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if path.suffix == ".parquet":
        df = pd.read_parquet(path)
    else:
        df = pd.read_csv(path, parse_dates=True)

    dt_col = None
    for candidate in ("datetime", "timestamp", "date", "time", "Date", "Datetime"):
        if candidate in df.columns:
            dt_col = candidate
            break
    if dt_col and not isinstance(df.index, pd.DatetimeIndex):
        df.index = pd.to_datetime(df[dt_col])
        df = df.drop(columns=[dt_col])
    elif not isinstance(df.index, pd.DatetimeIndex):
        df.index = pd.to_datetime(df.index)

    col_map = {}
    for col in df.columns:
        lc = col.lower().strip()
        if lc in ("open", "high", "low", "close", "volume"):
            col_map[col] = lc
    df = df.rename(columns=col_map)

    df.index.name = "datetime"
    return _validate(df, str(path))


# ── Main entry ──────────────────────────────────────────────────────────

def fetch(
    symbol: str,
    interval: str = "15m",
    start: datetime | None = None,
    end: datetime | None = None,
    refresh: bool = False,
) -> pd.DataFrame:
    cache = _cache_path(symbol, interval)
    sym = symbol.upper().replace("/", "")

    if cache.exists() and not refresh:
        df = pd.read_parquet(cache)
        df = _validate(df, f"cache {cache.name}")
        if start:
            df = df[df.index >= pd.Timestamp(start)]
        if end:
            df = df[df.index <= pd.Timestamp(end)]
        if len(df) > 0:
            return df

    if sym in ("BTCUSD", "BTCUSDT"):
        df = fetch_binance(sym, interval, start, end)
    else:
        csv_candidates = list(DATA_DIR.glob(f"{sym}*.*"))
        csv_candidates = [
            p for p in csv_candidates
            if p.suffix in (".csv", ".parquet", ".tsv") and p != cache
        ]
        if csv_candidates:
            df = load_csv(csv_candidates[0])
        else:
            raise FileNotFoundError(
                f"No data source for {sym}.\n"
                f"Options:\n"
                f"  1. Place a CSV/parquet file in {DATA_DIR}/{sym}_15m.csv\n"
                f"     (columns: datetime, open, high, low, close, volume)\n"
                f"  2. Export 15m data from TradingView: Chart → Export chart data\n"
                f"  3. Download from HistData.com or Dukascopy\n"
            )

    df.to_parquet(cache)
    if start:
        df = df[df.index >= pd.Timestamp(start)]
    if end:
        df = df[df.index <= pd.Timestamp(end)]
    return df
