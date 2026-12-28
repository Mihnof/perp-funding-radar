# Perp Funding Radar

Live perpetual futures funding rate arbitrage scanner for **Bybit**, **Bitget**, **OKX**, and **Hyperliquid**, delivered directly in Telegram.

- **Interactive Telegram Bot:** [@PerpFundingRadarBot](https://t.me/PerpFundingRadarBot)
- **Public 4-Hour Spreads Channel:** [@PerpFundingAlerts](https://t.me/PerpFundingAlerts)

---

## Why it exists

Perpetual futures exchanges settle funding on different schedules (`1h` on Hyperliquid, `1h / 4h / 8h` on Bitget/Bybit/OKX), which makes raw funding tables misleading when scanning for delta-neutral spreads manually.

Perp Funding Radar pulls public market endpoints across 4 exchanges (~2,500+ perp contracts), normalizes every contract to a comparable **8h rate and annualized APR** using exact `Decimal` math, filters out illiquid pairs by 24h volume, and surfaces the cleanest cross-exchange Long/Short spreads.

- **Read-only public market data** — zero exchange API keys required.
- **Interval-accurate normalization** — reads live per-contract funding intervals rather than assuming 8h everywhere.
- **Basis-trap & fee protection** — tags every spread as `✅ CLEAN` (`|Basis| ≤ 0.5%`), `🟡 WATCH`, or `⚠️ BASIS TRAP` (`> 1.5%`), and calculates real 4-leg taker **Fee Break-Even hours** (`Fee BE`).
- **Clean-only filter (`/clean`)** — strips out high-basis illusions so traders see actionable low-basis spreads first.

---

## Live Preview

| Interactive Scanner Bot (`/top`) | Public 4-Hour Alerts Channel |
| :---: | :---: |
| <img src="docs/bot-preview.jpg" width="360" alt="PerpFundingRadarBot live spreads" /> | <img src="docs/channel-preview.jpg" width="360" alt="Perp Funding Alerts channel" /> |

---

## Bot Commands

| Command | Description |
| :--- | :--- |
| `/top` | Live cross-exchange funding spreads ranked by APR (with `CLEAN` / `BASIS TRAP` badges & `Fee BE`) |
| `/clean` | Filtered low-basis spreads only (`|Basis| ≤ 0.5%`) |
| `/coin BTC` | Side-by-side funding & mark price breakdown across all 4 exchanges |
| `/alert 40` | Auto alerts every 5 min when a liquid pair crosses your APR threshold (PRO) |
| `/watch SOL` | Track specific coins in your personal watchlist (PRO) |
| `/pro` | Plan status and optional PRO upgrade (Top 15 + 5-min alerts + watchlist) |

---

## Supported Exchanges

| Exchange | Market | Funding Interval Handling |
| :--- | :--- | :--- |
| **Bybit** | Linear USDT Perps | Live contract interval normalized to 8h & APR |
| **Bitget** | USDT-M Futures | Live `current-fund-rate` interval (`1h / 4h / 8h`) |
| **OKX** | USDT Swap | Live `funding-rate` (`instId=ANY`) |
| **Hyperliquid** | USD Perps | `1h` rate normalized to 8h (`×8`) & APR |

---

## Feedback & Requests

Want another exchange added (e.g. Gate, KuCoin, dYdX, Drift) or a custom scanner/alert bot built for your own workflow? Open an issue here or message [@MihnofDev](https://t.me/MihnofDev).

*Disclaimer: Market data tool for informational purposes only; not financial advice.*
