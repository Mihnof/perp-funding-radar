# Perp Funding Radar

Live perpetual futures funding rate arbitrage scanner, basis-trap filter, and Open Interest crowding radar for **Bybit**, **Bitget**, **OKX**, and **Hyperliquid**.

- **Telegram Bot & Mini App:** [@PerpFundingRadarBot](https://t.me/PerpFundingRadarBot) · [Open Web Mini App](https://funding-radar-bot.onrender.com/app)
- **TG.app Verified Listing:** [tg.app/apps/perp-funding-radar](https://tg.app/apps/perp-funding-radar)
- **Public 4-Hour Spreads Channel:** [@PerpFundingAlerts](https://t.me/PerpFundingAlerts)

---

## Why it exists

Perpetual futures exchanges settle funding on different schedules (`1h` on Hyperliquid, `1h / 4h / 8h` on Bitget/Bybit/OKX), which makes raw funding tables misleading when scanning for delta-neutral spreads manually.

`scanner.py` pulls live public market endpoints across 4 exchanges (~2,500+ perp contracts) with **zero third-party dependencies** and exact `Decimal` math:

- **Interval-accurate normalization** — converts `1h / 4h / 8h` funding rates to comparable **8h %** and **APR %**.
- **Basis-trap & fee protection** — tags every spread as `CLEAN` (`|Basis| <= 0.5%`), `WATCH`, or `BASIS TRAP` (`> 1.5%`) and computes 4-leg taker **Fee Break-Even hours** (`Fee BE`).
- **OI Crowding Radar (`/whales`)** — flags extreme perp funding skew + Open Interest zones on Hyperliquid (with automatic Bybit/Bitget OI fallback).
- **100% Read-only** — zero exchange API keys required.

---

## Quick Start (CLI Scanner)

Requires **Python 3.11+** (standard library only, `pip install` not needed):

```bash
# Run a live cross-exchange scan right in your terminal
python scanner.py

# Run unit tests
python -m unittest discover -s tests -v
```

---

## Live Preview

| Telegram Mini App (`Clean Spreads`) | Telegram Mini App (`OI Crowd`) |
| :---: | :---: |
| <img src="docs/miniapp-clean.png" width="320" alt="Perp Funding Radar Mini App Clean Spreads" /> | <img src="docs/miniapp-crowding.png" width="320" alt="Perp Funding Radar Mini App OI Crowding" /> |

| Interactive Scanner Bot (`/top`) | Public 4-Hour Alerts Channel |
| :---: | :---: |
| <img src="docs/bot-preview.jpg" width="320" alt="PerpFundingRadarBot live spreads" /> | <img src="docs/channel-preview.jpg" width="320" alt="Perp Funding Alerts channel" /> |

---

## Bot Commands

| Command | Description |
| :--- | :--- |
| `/top` | Live cross-exchange funding spreads ranked by APR (`CLEAN` / `BASIS TRAP` badges & `Fee BE`) |
| `/clean` | Filtered low-basis spreads only (`\|Basis\| <= 0.5%`) |
| `/whales` | Extreme perpetual funding crowding & Open Interest radar |
| `/coin BTC` | Side-by-side funding & mark price breakdown across all 4 exchanges |
| `/trial` | Claim a one-time 7-day PRO trial in exchange for product feedback |
| `/alert 40` | Auto alerts every 5 min when a liquid pair crosses your APR threshold (PRO) |
| `/watch SOL` | Track specific coins in your personal watchlist (PRO) |

---

## Supported Exchanges

| Exchange | Market | Funding Interval & OI Handling |
| :--- | :--- | :--- |
| **Bybit** | Linear USDT Perps | Live contract interval, `openInterestValue`, 24h change |
| **Bitget** | USDT-M Futures | Live `current-fund-rate` interval (`1h / 4h / 8h`), OI |
| **OKX** | USDT Swap | Live `funding-rate` (`instId=ANY`) |
| **Hyperliquid** | USD Perps | `1h` rate normalized to 8h (`x8`) & APR, live OI & 24h change |

---

## Feedback & Custom Bots

Want another exchange added (e.g. Gate, KuCoin, dYdX, Drift) or a custom scanner/alert bot built for your workflow? Open an issue here or message [@MihnofDev](https://t.me/MihnofDev).

*Disclaimer: Market data tool for informational purposes only; not financial advice.*
