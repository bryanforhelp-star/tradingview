"""Generate markdown backtest reports with PASS/FAIL verdict."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from backtest.engine import Stats
from backtest.walk_forward import WalkForwardResult

REPORTS_DIR = Path(__file__).resolve().parent.parent / "reports"
REPORTS_DIR.mkdir(exist_ok=True)

MIN_TRADES = 100
MIN_EXPECTANCY_R = 0.20
MIN_PROFIT_FACTOR = 1.3
MAX_DRAWDOWN_R = 25.0


def _verdict(stats: Stats, wf: WalkForwardResult | None) -> tuple[bool, list[str]]:
    failures: list[str] = []

    if stats.trade_count < MIN_TRADES:
        failures.append(
            f"Trade count {stats.trade_count} < {MIN_TRADES}"
        )
    if stats.net_expectancy_r < MIN_EXPECTANCY_R:
        failures.append(
            f"Net expectancy {stats.net_expectancy_r:.3f}R < {MIN_EXPECTANCY_R}R"
        )
    if stats.profit_factor < MIN_PROFIT_FACTOR:
        failures.append(
            f"Profit factor {stats.profit_factor:.2f} < {MIN_PROFIT_FACTOR}"
        )
    if stats.max_drawdown_r > MAX_DRAWDOWN_R:
        failures.append(
            f"Max drawdown {stats.max_drawdown_r:.1f}R > {MAX_DRAWDOWN_R}R"
        )

    if wf and not wf.robust:
        failures.append(
            f"Walk-forward: {wf.positive_windows}/{wf.total_windows} positive "
            f"(need {wf.min_required})"
        )

    best_year_r = max(
        (y["total_r"] for y in stats.by_year.values()), default=0.0
    )
    total_r = sum(y["total_r"] for y in stats.by_year.values())
    if total_r > 0 and best_year_r > 0:
        remaining = total_r - best_year_r
        if remaining <= 0:
            failures.append(
                "Removing best year leaves zero or negative total R"
            )

    return len(failures) == 0, failures


def generate(
    stats: Stats,
    wf: WalkForwardResult | None = None,
    params_dict: dict | None = None,
) -> str:
    passed, failures = _verdict(stats, wf)
    verdict = "PASS" if passed else "FAIL"

    lines = [
        f"# Backtest Report: asian-sweep on {stats.symbol} {stats.interval}",
        "",
        f"**Verdict: {verdict}**",
        "",
        f"Period: {stats.start} to {stats.end}",
        "",
        "## Summary",
        "",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Trades | {stats.trade_count} |",
        f"| Wins / Losses | {stats.wins} / {stats.losses} |",
        f"| Win rate | {stats.win_rate:.1%} |",
        f"| Gross expectancy | {stats.gross_expectancy_r:.3f} R |",
        f"| **Net expectancy** | **{stats.net_expectancy_r:.3f} R** |",
        f"| Profit factor | {stats.profit_factor:.2f} |",
        f"| Max drawdown | {stats.max_drawdown_r:.1f} R |",
        f"| Sharpe (per-trade) | {stats.sharpe:.2f} |",
        f"| Avg bars held | {stats.avg_bars_held:.1f} |",
        f"| Best trade | {stats.best_trade_r:.2f} R |",
        f"| Worst trade | {stats.worst_trade_r:.2f} R |",
        "",
    ]

    if stats.by_year:
        lines.extend([
            "## By Year",
            "",
            "| Year | Trades | Win Rate | Expectancy (R) | Total R |",
            "|------|--------|----------|----------------|---------|",
        ])
        for yr in sorted(stats.by_year):
            y = stats.by_year[yr]
            lines.append(
                f"| {yr} | {y['trades']} | {y['win_rate']:.1%} "
                f"| {y['expectancy_r']:.3f} | {y['total_r']:.1f} |"
            )
        lines.append("")

    if wf:
        lines.extend([
            "## Walk-Forward Analysis",
            "",
            f"Windows: {wf.total_windows}, "
            f"Positive: {wf.positive_windows}, "
            f"Required: {wf.min_required}, "
            f"**{'ROBUST' if wf.robust else 'NOT ROBUST'}**",
            "",
            "| Window | Period | Trades | Expectancy (R) | Win Rate | PF | Pass |",
            "|--------|--------|--------|----------------|----------|-----|------|",
        ])
        for w in wf.windows:
            mark = "yes" if w.positive else "no"
            lines.append(
                f"| {w.window} | {w.start} – {w.end} | {w.trade_count} "
                f"| {w.net_expectancy_r:.3f} | {w.win_rate:.1%} "
                f"| {w.profit_factor:.2f} | {mark} |"
            )
        lines.append("")

    if params_dict:
        lines.extend([
            "## Parameters",
            "",
        ])
        for k, v in params_dict.items():
            lines.append(f"- `{k}`: {v}")
        lines.append("")

    lines.extend([
        "## Pass/Fail Criteria",
        "",
        f"| Criterion | Required | Status |",
        f"|-----------|----------|--------|",
        f"| Trade count | >= {MIN_TRADES} | {'PASS' if stats.trade_count >= MIN_TRADES else 'FAIL'} |",
        f"| Net expectancy | >= {MIN_EXPECTANCY_R} R | {'PASS' if stats.net_expectancy_r >= MIN_EXPECTANCY_R else 'FAIL'} |",
        f"| Profit factor | >= {MIN_PROFIT_FACTOR} | {'PASS' if stats.profit_factor >= MIN_PROFIT_FACTOR else 'FAIL'} |",
        f"| Max drawdown | <= {MAX_DRAWDOWN_R} R | {'PASS' if stats.max_drawdown_r <= MAX_DRAWDOWN_R else 'FAIL'} |",
    ])
    if wf:
        lines.append(
            f"| Walk-forward | >= {wf.min_required}/{wf.total_windows} positive "
            f"| {'PASS' if wf.robust else 'FAIL'} |"
        )
    lines.append("")

    if failures:
        lines.extend([
            "## Failures",
            "",
        ])
        for f in failures:
            lines.append(f"- {f}")
        lines.append("")

    lines.extend([
        "---",
        f"*Generated by backtest CLI*",
    ])

    return "\n".join(lines)


def save(
    stats: Stats,
    wf: WalkForwardResult | None = None,
    params_dict: dict | None = None,
) -> Path:
    content = generate(stats, wf, params_dict)
    today = date.today().isoformat()
    filename = f"{today}_{stats.symbol}_asian-sweep.md"
    path = REPORTS_DIR / filename
    path.write_text(content)
    return path
