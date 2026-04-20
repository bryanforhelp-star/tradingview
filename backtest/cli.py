"""CLI entry point: fetch data, run backtest, generate reports."""

from __future__ import annotations

from datetime import datetime

import click
from rich.console import Console
from rich.table import Table

console = Console()


@click.group()
def cli():
    """Backtest CLI — does this rule have edge?"""
    pass


@cli.command()
@click.argument("symbol")
@click.option("--interval", "-i", default="15m")
@click.option("--since", default="2020-01-01", help="Start date YYYY-MM-DD")
@click.option("--until", default=None, help="End date YYYY-MM-DD")
@click.option("--refresh", is_flag=True, help="Re-fetch even if cached")
def fetch(symbol: str, interval: str, since: str, until: str | None, refresh: bool):
    """Fetch and cache historical data."""
    from backtest.data import fetch as do_fetch

    start = datetime.strptime(since, "%Y-%m-%d")
    end = datetime.strptime(until, "%Y-%m-%d") if until else datetime.now()

    console.print(f"Fetching {symbol} {interval} from {since}...")
    df = do_fetch(symbol, interval, start, end, refresh=refresh)
    console.print(
        f"[green]Cached {len(df)} bars[/green] — "
        f"{df.index[0].date()} to {df.index[-1].date()}"
    )


@cli.command()
@click.argument("symbol")
@click.option("--interval", "-i", default="15m")
@click.option("--since", default="2020-01-01")
@click.option("--until", default=None)
@click.option("--walk-forward", "-w", "wf_windows", default=4, type=int)
@click.option("--sweep-atr", default=0.15, type=float)
@click.option("--stop-atr", default=0.20, type=float)
@click.option("--rr", default=2.0, type=float)
@click.option("--asian-start", default=23, type=int)
@click.option("--asian-end", default=6, type=int)
@click.option("--window-start", default=6, type=int)
@click.option("--window-end", default=11, type=int)
def run(
    symbol: str,
    interval: str,
    since: str,
    until: str | None,
    wf_windows: int,
    sweep_atr: float,
    stop_atr: float,
    rr: float,
    asian_start: int,
    asian_end: int,
    window_start: int,
    window_end: int,
):
    """Run backtest with walk-forward analysis."""
    from backtest.data import fetch as do_fetch
    from backtest.engine import run as do_run
    from backtest.report import save
    from backtest.rule import Params
    from backtest.walk_forward import walk_forward

    params = Params(
        asian_start_utc=asian_start,
        asian_end_utc=asian_end,
        window_start_utc=window_start,
        window_end_utc=window_end,
        sweep_atr_mult=sweep_atr,
        stop_atr_mult=stop_atr,
        rr_target=rr,
    )

    start = datetime.strptime(since, "%Y-%m-%d")
    end = datetime.strptime(until, "%Y-%m-%d") if until else datetime.now()

    console.print(f"Loading {symbol} {interval}...")
    bars = do_fetch(symbol, interval, start, end)
    console.print(f"Loaded {len(bars)} bars: {bars.index[0].date()} – {bars.index[-1].date()}")

    console.print("Running backtest...")
    stats = do_run(bars, symbol, interval, params)

    if stats.trade_count == 0:
        console.print("[red]No trades found.[/red] Check parameters and data range.")
        return

    table = Table(title=f"Backtest: asian-sweep on {symbol}")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    table.add_row("Trades", str(stats.trade_count))
    table.add_row("Win rate", f"{stats.win_rate:.1%}")
    table.add_row("Gross expectancy", f"{stats.gross_expectancy_r:.3f} R")
    table.add_row("Net expectancy", f"{stats.net_expectancy_r:.3f} R")
    table.add_row("Profit factor", f"{stats.profit_factor:.2f}")
    table.add_row("Max drawdown", f"{stats.max_drawdown_r:.1f} R")
    table.add_row("Sharpe", f"{stats.sharpe:.2f}")
    console.print(table)

    console.print(f"\nRunning walk-forward ({wf_windows} windows)...")
    wf = walk_forward(bars, symbol, interval, wf_windows, params)

    wf_table = Table(title="Walk-Forward")
    wf_table.add_column("Window")
    wf_table.add_column("Period")
    wf_table.add_column("Trades", justify="right")
    wf_table.add_column("Expect (R)", justify="right")
    wf_table.add_column("Pass")
    for w in wf.windows:
        wf_table.add_row(
            str(w.window),
            f"{w.start} – {w.end}",
            str(w.trade_count),
            f"{w.net_expectancy_r:.3f}",
            "[green]yes[/green]" if w.positive else "[red]no[/red]",
        )
    console.print(wf_table)

    params_dict = {
        "sweep_atr_mult": params.sweep_atr_mult,
        "stop_atr_mult": params.stop_atr_mult,
        "rr_target": params.rr_target,
        "asian_range": f"{params.asian_start_utc}:00–{params.asian_end_utc}:00 UTC",
        "trade_window": f"{params.window_start_utc}:00–{params.window_end_utc}:00 UTC",
    }
    path = save(stats, wf, params_dict)

    verdict = "[green]PASS[/green]" if stats.net_expectancy_r >= 0.20 else "[red]FAIL[/red]"
    console.print(f"\nVerdict: {verdict}")
    console.print(f"Report saved: {path}")


@cli.command("check-lookahead")
@click.argument("symbol")
@click.option("--interval", "-i", default="15m")
@click.option("--since", default="2020-01-01")
def check_lookahead(symbol: str, interval: str, since: str):
    """Verify no lookahead bias: truncated data must produce identical trades."""
    from backtest.data import fetch as do_fetch
    from backtest.rule import asian_sweep, Params

    start = datetime.strptime(since, "%Y-%m-%d")
    bars = do_fetch(symbol, interval, start)

    n = len(bars)
    cut = int(n * 0.7)

    console.print(f"Full dataset: {n} bars, truncated: {cut} bars")

    full_trades = asian_sweep(bars)
    trunc_trades = asian_sweep(bars.iloc[:cut])

    full_in_range = [
        t for t in full_trades
        if bars.index.get_loc(t.signal.sweep_bar_ts) < cut - 50
    ]
    trunc_in_range = [
        t for t in trunc_trades
        if bars.index.get_loc(t.signal.sweep_bar_ts) < cut - 50
    ]

    mismatches = 0
    for i, (a, b) in enumerate(zip(full_in_range, trunc_in_range)):
        if (
            a.signal.date != b.signal.date
            or a.signal.side != b.signal.side
            or abs(a.signal.entry - b.signal.entry) > 0.001
        ):
            mismatches += 1
            console.print(
                f"[red]Mismatch[/red] trade {i}: "
                f"full={a.signal.date} {a.signal.side} @ {a.signal.entry:.2f} vs "
                f"trunc={b.signal.date} {b.signal.side} @ {b.signal.entry:.2f}"
            )

    if len(full_in_range) != len(trunc_in_range):
        console.print(
            f"[red]Trade count differs[/red]: "
            f"full={len(full_in_range)}, trunc={len(trunc_in_range)}"
        )
    elif mismatches == 0:
        console.print(
            f"[green]No lookahead detected[/green]: "
            f"{len(trunc_in_range)} trades match exactly"
        )
    else:
        console.print(f"[red]{mismatches} mismatches found[/red]")
