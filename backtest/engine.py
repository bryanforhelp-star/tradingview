"""Run a rule over data, apply costs, produce stats."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from backtest.costs import CostModel, get_cost_model
from backtest.rule import Params, Trade, asian_sweep


@dataclass
class Stats:
    symbol: str
    interval: str
    start: str
    end: str
    trade_count: int
    wins: int
    losses: int
    win_rate: float
    gross_expectancy_r: float
    net_expectancy_r: float
    profit_factor: float
    max_drawdown_r: float
    sharpe: float
    avg_bars_held: float
    best_trade_r: float
    worst_trade_r: float
    by_year: dict[int, dict]
    trades: list[Trade]


def run(
    bars: pd.DataFrame,
    symbol: str,
    interval: str = "15m",
    params: Params | None = None,
) -> Stats:
    cost_model = get_cost_model(symbol)
    trades = asian_sweep(bars, params)

    if not trades:
        return Stats(
            symbol=symbol,
            interval=interval,
            start=str(bars.index[0].date()),
            end=str(bars.index[-1].date()),
            trade_count=0,
            wins=0, losses=0, win_rate=0.0,
            gross_expectancy_r=0.0,
            net_expectancy_r=0.0,
            profit_factor=0.0,
            max_drawdown_r=0.0,
            sharpe=0.0,
            avg_bars_held=0.0,
            best_trade_r=0.0,
            worst_trade_r=0.0,
            by_year={},
            trades=[],
        )

    gross_pnl_r = [t.pnl_r for t in trades]
    net_pnl_r = []
    for t in trades:
        hour = t.signal.entry_bar_ts.hour
        cost = cost_model.total_cost(hour)
        cost_r = cost / t.signal.risk if t.signal.risk > 0 else 0.0
        net_pnl_r.append(t.pnl_r - cost_r)

    gross = np.array(gross_pnl_r)
    net = np.array(net_pnl_r)

    wins_mask = net > 0
    losses_mask = net <= 0
    win_count = int(wins_mask.sum())
    loss_count = int(losses_mask.sum())

    gross_profits = net[wins_mask].sum() if wins_mask.any() else 0.0
    gross_losses = abs(net[losses_mask].sum()) if losses_mask.any() else 0.0
    pf = gross_profits / gross_losses if gross_losses > 0 else float("inf")

    equity = np.cumsum(net)
    peak = np.maximum.accumulate(equity)
    dd = peak - equity
    max_dd = float(dd.max()) if len(dd) > 0 else 0.0

    mean_r = float(net.mean())
    std_r = float(net.std()) if len(net) > 1 else 0.0
    sharpe = mean_r / std_r if std_r > 0 else 0.0

    by_year: dict[int, dict] = {}
    for i, t in enumerate(trades):
        yr = t.signal.date.year
        if yr not in by_year:
            by_year[yr] = {"trades": 0, "net_r": [], "wins": 0}
        by_year[yr]["trades"] += 1
        by_year[yr]["net_r"].append(net_pnl_r[i])
        if net_pnl_r[i] > 0:
            by_year[yr]["wins"] += 1

    for yr in by_year:
        arr = np.array(by_year[yr]["net_r"])
        by_year[yr]["expectancy_r"] = float(arr.mean())
        by_year[yr]["total_r"] = float(arr.sum())
        by_year[yr]["win_rate"] = by_year[yr]["wins"] / by_year[yr]["trades"]
        del by_year[yr]["net_r"]

    return Stats(
        symbol=symbol,
        interval=interval,
        start=str(bars.index[0].date()),
        end=str(bars.index[-1].date()),
        trade_count=len(trades),
        wins=win_count,
        losses=loss_count,
        win_rate=win_count / len(trades),
        gross_expectancy_r=float(gross.mean()),
        net_expectancy_r=mean_r,
        profit_factor=pf,
        max_drawdown_r=max_dd,
        sharpe=sharpe,
        avg_bars_held=float(np.mean([t.bars_held for t in trades])),
        best_trade_r=float(net.max()),
        worst_trade_r=float(net.min()),
        by_year=by_year,
        trades=trades,
    )
