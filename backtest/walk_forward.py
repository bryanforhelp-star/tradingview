"""Walk-forward analysis: split history into windows, test out-of-sample."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from backtest.engine import Stats, run
from backtest.rule import Params


@dataclass
class WindowResult:
    window: int
    start: str
    end: str
    trade_count: int
    net_expectancy_r: float
    win_rate: float
    profit_factor: float
    positive: bool


@dataclass
class WalkForwardResult:
    windows: list[WindowResult]
    positive_windows: int
    total_windows: int
    robust: bool
    min_required: int


def walk_forward(
    bars: pd.DataFrame,
    symbol: str,
    interval: str = "15m",
    n_windows: int = 4,
    params: Params | None = None,
    min_positive: int | None = None,
) -> WalkForwardResult:
    if min_positive is None:
        min_positive = max(1, n_windows - 1)

    dates = bars.index
    total = len(dates)
    window_size = total // n_windows

    results: list[WindowResult] = []

    for w in range(n_windows):
        start_idx = w * window_size
        end_idx = (w + 1) * window_size if w < n_windows - 1 else total
        window_bars = bars.iloc[start_idx:end_idx]

        if len(window_bars) < 100:
            results.append(WindowResult(
                window=w + 1,
                start=str(window_bars.index[0].date()),
                end=str(window_bars.index[-1].date()),
                trade_count=0,
                net_expectancy_r=0.0,
                win_rate=0.0,
                profit_factor=0.0,
                positive=False,
            ))
            continue

        stats = run(window_bars, symbol, interval, params)
        results.append(WindowResult(
            window=w + 1,
            start=stats.start,
            end=stats.end,
            trade_count=stats.trade_count,
            net_expectancy_r=stats.net_expectancy_r,
            win_rate=stats.win_rate,
            profit_factor=stats.profit_factor,
            positive=stats.net_expectancy_r > 0 and stats.trade_count >= 10,
        ))

    positive = sum(1 for r in results if r.positive)

    return WalkForwardResult(
        windows=results,
        positive_windows=positive,
        total_windows=n_windows,
        robust=positive >= min_positive,
        min_required=min_positive,
    )
