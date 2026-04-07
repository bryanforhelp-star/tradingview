# TradingView MCP Setup Guide

## Prerequisites
- TradingView Desktop app (not the web version)
- Node.js (v18+)
- Claude Code CLI

## Step 1: Install TradingView MCP Server

```bash
git clone https://github.com/anthropics/tradingview-mcp.git
cd tradingview-mcp
npm install
```

## Step 2: Launch TradingView with Remote Debugging

### macOS
```bash
open -a "TradingView" --args --remote-debugging-port=9222
```

### Windows
```bash
"C:\Program Files\TradingView\TradingView.exe" --remote-debugging-port=9222
```

### Linux
```bash
tradingview --remote-debugging-port=9222
```

## Step 3: Configure Claude Code MCP

Add to your Claude Code MCP settings (`~/.claude/settings.json` or project `.mcp.json`):

```json
{
  "mcpServers": {
    "tradingview": {
      "command": "node",
      "args": ["/path/to/tradingview-mcp/src/index.js"],
      "env": {
        "TRADINGVIEW_PORT": "9222"
      }
    }
  }
}
```

## Step 4: Verify Connection

Start Claude Code in this project directory and ask:
- "What symbol is currently on the chart?"
- "Get the current price of AAPL"

If Claude can read your chart data, the MCP connection is working.

## What You Can Do

Once connected, Claude can:
- Read real-time quotes and OHLCV data
- Switch symbols and timeframes
- Add/remove indicators (RSI, MACD, Bollinger Bands, etc.)
- Write and debug Pine Script
- Step through replay/backtest bars
- Create drawings and alerts
- Capture chart screenshots for analysis

All communication stays local (localhost:9222).
