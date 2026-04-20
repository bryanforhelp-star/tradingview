"""Generate synthetic OHLC data for engine testing.

NOT for real backtesting — only to verify the pipeline
(rule detection, cost application, walk-forward, reporting) works.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd


def generate_bars(
    start: datetime = datetime(2022, 1, 3),
    days: int = 500,
    interval_minutes: int = 15,
    base_price: float = 30000.0,
    volatility: float = 0.001,
    seed: int = 42,
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)

    bars_per_day = (24 * 60) // interval_minutes
    total_bars = days * bars_per_day

    timestamps = pd.date_range(
        start=start,
        periods=total_bars,
        freq=f"{interval_minutes}min",
    )

    # skip weekends
    mask = timestamps.dayofweek < 5
    timestamps = timestamps[mask]
    n = len(timestamps)

    returns = rng.normal(0, volatility, n)
    cum = np.cumsum(returns)
    close = base_price * np.exp(cum)

    noise = rng.uniform(0.0005, 0.003, n)
    high = close * (1 + noise)
    low = close * (1 - noise)
    open_ = np.roll(close, 1)
    open_[0] = base_price
    volume = rng.uniform(100, 1000, n)

    # clamp open within high/low
    open_ = np.clip(open_, low, high)

    df = pd.DataFrame({
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
    }, index=timestamps)
    df.index.name = "datetime"

    return df
