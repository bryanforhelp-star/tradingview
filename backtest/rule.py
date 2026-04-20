"""Asian-range liquidity sweep — mechanical rule from OHLC bars.

No LLM, no visual interpretation. Pure function: bars in, trades out.

ANTI-LOOKAHEAD DISCIPLINE:
- ATR uses only data up to the current bar (rolling window, no future).
- Asian range computed from bars strictly before the trade window.
- Entry is NEXT bar open after the sweep bar (never the sweep bar itself).
- SL/TP checked from the bar AFTER entry onward.
- When a bar hits both SL and TP, SL is taken (pessimistic assumption).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Params:
    asian_start_utc: int = 23
    asian_end_utc: int = 6
    window_start_utc: int = 6
    window_end_utc: int = 11
    sweep_atr_mult: float = 0.15
    stop_atr_mult: float = 0.20
    rr_target: float = 2.0
    atr_period: int = 14
    min_asian_bars: int = 4

    @property
    def asian_hours(self) -> int:
        if self.asian_start_utc > self.asian_end_utc:
            return 24 - self.asian_start_utc + self.asian_end_utc
        return self.asian_end_utc - self.asian_start_utc


DEFAULT_PARAMS = Params()


@dataclass
class Signal:
    date: date
    timestamp: pd.Timestamp
    side: str
    entry: float
    stop: float
    target: float
    risk: float
    asian_high: float
    asian_low: float
    atr: float
    sweep_bar_ts: pd.Timestamp
    entry_bar_ts: pd.Timestamp


@dataclass
class Trade:
    signal: Signal
    exit_price: float
    exit_timestamp: pd.Timestamp
    exit_reason: str  # "target", "stop", "eod", "data_end"
    pnl_r: float
    pnl_price: float
    bars_held: int


def _compute_atr(bars: pd.DataFrame, period: int) -> pd.Series:
    h = bars["high"]
    lo = bars["low"]
    pc = bars["close"].shift(1)
    tr = pd.concat([h - lo, (h - pc).abs(), (lo - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(period, min_periods=period).mean()


def _get_trade_dates(bars: pd.DataFrame, p: Params) -> list[date]:
    mask = (bars.index.hour >= p.window_start_utc) & (bars.index.hour < p.window_end_utc)
    return sorted(set(bars.index[mask].date))


def _asian_range(
    bars: pd.DataFrame, trade_date: date, p: Params
) -> tuple[float, float, pd.Timestamp] | None:
    td = pd.Timestamp(trade_date)

    if p.asian_start_utc > p.asian_end_utc:
        start = td - pd.Timedelta(hours=24 - p.asian_start_utc)
    else:
        start = td + pd.Timedelta(hours=p.asian_start_utc)
    end = td + pd.Timedelta(hours=p.asian_end_utc)

    ab = bars[(bars.index >= start) & (bars.index < end)]
    if len(ab) < p.min_asian_bars:
        return None
    return ab["high"].max(), ab["low"].min(), ab.index[-1]


def _simulate_exit(
    bars: pd.DataFrame,
    entry_idx: int,
    signal: Signal,
    p: Params,
) -> Trade | None:
    entry_date = bars.index[entry_idx].date()
    risk = signal.risk
    if risk <= 0:
        return None

    for offset in range(1, len(bars) - entry_idx):
        i = entry_idx + offset
        bar = bars.iloc[i]
        ts = bars.index[i]

        is_past_window = (
            ts.date() > entry_date
            or (ts.date() == entry_date and ts.hour >= p.window_end_utc)
        )

        if signal.side == "long":
            hit_stop = bar["low"] <= signal.stop
            hit_target = bar["high"] >= signal.target
        else:
            hit_stop = bar["high"] >= signal.stop
            hit_target = bar["low"] <= signal.target

        if hit_stop and hit_target:
            hit_target = False  # pessimistic: take the loss

        if hit_stop:
            pnl = -risk if True else 0
            return Trade(
                signal=signal,
                exit_price=signal.stop,
                exit_timestamp=ts,
                exit_reason="stop",
                pnl_r=-1.0,
                pnl_price=-risk if signal.side == "long" else -risk,
                bars_held=offset,
            )

        if hit_target:
            pnl_price = signal.target - signal.entry
            if signal.side == "short":
                pnl_price = signal.entry - signal.target
            return Trade(
                signal=signal,
                exit_price=signal.target,
                exit_timestamp=ts,
                exit_reason="target",
                pnl_r=pnl_price / risk,
                pnl_price=pnl_price,
                bars_held=offset,
            )

        if is_past_window:
            exit_price = bar["open"]
            if signal.side == "long":
                pnl_price = exit_price - signal.entry
            else:
                pnl_price = signal.entry - exit_price
            return Trade(
                signal=signal,
                exit_price=exit_price,
                exit_timestamp=ts,
                exit_reason="eod",
                pnl_r=pnl_price / risk,
                pnl_price=pnl_price,
                bars_held=offset,
            )

    last = bars.iloc[-1]
    if signal.side == "long":
        pnl_price = last["close"] - signal.entry
    else:
        pnl_price = signal.entry - last["close"]
    return Trade(
        signal=signal,
        exit_price=last["close"],
        exit_timestamp=bars.index[-1],
        exit_reason="data_end",
        pnl_r=pnl_price / risk,
        pnl_price=pnl_price,
        bars_held=len(bars) - entry_idx - 1,
    )


def asian_sweep(bars: pd.DataFrame, params: Params | None = None) -> list[Trade]:
    p = params or DEFAULT_PARAMS
    atr = _compute_atr(bars, p.atr_period)
    trade_dates = _get_trade_dates(bars, p)
    trades: list[Trade] = []

    for td in trade_dates:
        ar = _asian_range(bars, td, p)
        if ar is None:
            continue
        asian_high, asian_low, last_asian_ts = ar

        last_asian_pos = bars.index.get_loc(last_asian_ts)
        if isinstance(last_asian_pos, slice):
            last_asian_pos = last_asian_pos.stop - 1
        atr_val = atr.iloc[last_asian_pos]
        if pd.isna(atr_val) or atr_val <= 0:
            continue

        sweep_thresh = p.sweep_atr_mult * atr_val
        stop_dist = p.stop_atr_mult * atr_val

        window_mask = (
            (bars.index.date == td)
            & (bars.index.hour >= p.window_start_utc)
            & (bars.index.hour < p.window_end_utc)
        )
        window_bars = bars[window_mask]

        traded = False
        for ts, bar in window_bars.iterrows():
            if traded:
                break

            high_swept = (
                bar["high"] >= asian_high + sweep_thresh
                and bar["close"] < asian_high
            )
            low_swept = (
                bar["low"] <= asian_low - sweep_thresh
                and bar["close"] > asian_low
            )

            if high_swept and low_swept:
                continue

            if not high_swept and not low_swept:
                continue

            bar_pos = bars.index.get_loc(ts)
            if isinstance(bar_pos, slice):
                bar_pos = bar_pos.start
            if bar_pos + 1 >= len(bars):
                continue

            entry_bar = bars.iloc[bar_pos + 1]
            entry_ts = bars.index[bar_pos + 1]
            entry_price = entry_bar["open"]

            if high_swept:
                side = "short"
                stop = entry_price + stop_dist
                target = entry_price - p.rr_target * stop_dist
            else:
                side = "long"
                stop = entry_price - stop_dist
                target = entry_price + p.rr_target * stop_dist

            risk = abs(entry_price - stop)

            signal = Signal(
                date=td,
                timestamp=ts,
                side=side,
                entry=entry_price,
                stop=stop,
                target=target,
                risk=risk,
                asian_high=asian_high,
                asian_low=asian_low,
                atr=atr_val,
                sweep_bar_ts=ts,
                entry_bar_ts=entry_ts,
            )

            trade = _simulate_exit(bars, bar_pos + 1, signal, p)
            if trade is not None:
                trades.append(trade)
                traded = True

    return trades
