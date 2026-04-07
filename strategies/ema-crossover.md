# EMA Crossover Strategy

## Overview
A trend-following strategy based on Exponential Moving Average crossovers.

## Rules

### Entry (Long)
- Fast EMA (9) crosses above Slow EMA (21)

### Exit
- Fast EMA crosses below Slow EMA (signal exit)
- Stop Loss: 2% below entry price
- Take Profit: 4% above entry price

## Parameters
| Parameter | Default | Description |
|-----------|---------|-------------|
| Fast EMA Length | 9 | Period for fast EMA |
| Slow EMA Length | 21 | Period for slow EMA |
| Stop Loss % | 2.0 | Stop loss percentage |
| Take Profit % | 4.0 | Take profit percentage |

## Risk Management
- Position sizing: 100% of equity (adjust based on risk tolerance)
- Risk/Reward ratio: 1:2 (default settings)

## Best Used On
- Trending markets
- Higher timeframes (1H, 4H, Daily)
- Liquid instruments (major forex pairs, large-cap stocks, BTC/ETH)

## Backtesting Notes
- Run backtests on TradingView Strategy Tester
- Test across multiple timeframes and instruments
- Record results in this section
