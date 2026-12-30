"""
Cross-exchange perpetual funding rate scanner for Bybit, Bitget, OKX, and Hyperliquid.
Zero third-party dependencies (Python 3.11+, fixed-point Decimal math).
"""
from __future__ import annotations

import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Callable

HOURS_PER_YEAR = Decimal("8760")
EIGHT = Decimal("8")
HUNDRED = Decimal("100")

# Standard perp taker fee per leg (%) used for round-trip (4-leg) break-even estimation.
EXCHANGE_TAKER_FEE_PCT: dict[str, Decimal] = {
    "Hyperliquid": Decimal("0.035"),
    "OKX": Decimal("0.050"),
    "Bybit": Decimal("0.055"),
    "Bitget": Decimal("0.060"),
}
DEFAULT_TAKER_FEE_PCT = Decimal("0.055")
CLEAN_MAX_BASIS_PCT = Decimal("0.50")
WATCH_MAX_BASIS_PCT = Decimal("1.50")


@dataclass(frozen=True)
class FundingQuote:
    exchange: str
    base: str
    symbol: str
    rate: Decimal            # raw funding rate per interval (e.g. 0.0001 = 0.01%)
    interval_hours: Decimal  # 1, 4, or 8
    mark_price: Decimal
    volume_24h_usd: Decimal
    open_interest_usd: Decimal = Decimal("0")
    change_24h_pct: Decimal = Decimal("0")

    @property
    def rate_8h_pct(self) -> Decimal:
        """Funding rate normalized to an 8-hour window, in percent."""
        if self.interval_hours <= 0:
            return Decimal("0")
        return (self.rate * (EIGHT / self.interval_hours) * HUNDRED).quantize(Decimal("0.0001"))

    @property
    def apr_pct(self) -> Decimal:
        """Simple annualized funding rate, in percent."""
        if self.interval_hours <= 0:
            return Decimal("0")
        return (self.rate * (HOURS_PER_YEAR / self.interval_hours) * HUNDRED).quantize(Decimal("0.01"))


@dataclass(frozen=True)
class FundingSpread:
    base: str
    long_exchange: str
    long_rate_8h_pct: Decimal
    long_apr_pct: Decimal
    long_mark: Decimal
    short_exchange: str
    short_rate_8h_pct: Decimal
    short_apr_pct: Decimal
    short_mark: Decimal
    spread_8h_pct: Decimal
    spread_apr_pct: Decimal
    price_basis_pct: Decimal
    min_volume_24h_usd: Decimal

    @property
    def round_trip_fee_pct(self) -> Decimal:
        """Estimated 4-leg taker fee (open+close both legs) in percent."""
        long_fee = EXCHANGE_TAKER_FEE_PCT.get(self.long_exchange, DEFAULT_TAKER_FEE_PCT)
        short_fee = EXCHANGE_TAKER_FEE_PCT.get(self.short_exchange, DEFAULT_TAKER_FEE_PCT)
        return ((long_fee + short_fee) * Decimal("2")).quantize(Decimal("0.001"))

    @property
    def breakeven_hours(self) -> Decimal | None:
        """Hours of current funding spread needed to recover 4-leg taker fees."""
        if self.spread_8h_pct <= 0:
            return None
        return ((self.round_trip_fee_pct / self.spread_8h_pct) * EIGHT).quantize(Decimal("0.1"))

    @property
    def basis_status(self) -> str:
        ab = abs(self.price_basis_pct)
        if ab <= CLEAN_MAX_BASIS_PCT:
            return "CLEAN"
        if ab <= WATCH_MAX_BASIS_PCT:
            return "WATCH"
        return "TRAP"

    @property
    def basis_badge(self) -> str:
        return {
            "CLEAN": "✅ CLEAN",
            "WATCH": "🟡 WATCH",
            "TRAP": "⚠️ BASIS TRAP",
        }[self.basis_status]


def _request_json(url: str, body: dict | None = None, timeout: float = 15.0) -> dict | list:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/json",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _dec(val: object, default: str = "0") -> Decimal:
    s = str(val).strip() if val is not None else ""
    if not s:
        return Decimal(default)
    return Decimal(s)


def _normalize_base(raw: str) -> str:
    s = raw.upper().strip()
    for suffix in ("-USDT-SWAP", "-USDT", "USDT", "PERP"):
        if s.endswith(suffix) and len(s) > len(suffix):
            s = s[: -len(suffix)]
    return s


def fetch_bybit() -> list[FundingQuote]:
    data = _request_json("https://api.bybit.com/v5/market/tickers?category=linear")
    out: list[FundingQuote] = []
    for item in data.get("result", {}).get("list", []):
        sym = item.get("symbol", "")
        if not sym.endswith("USDT"):
            continue
        fr = item.get("fundingRate", "")
        if fr == "":
            continue
        interval = _dec(item.get("fundingIntervalHour"), "8")
        if interval <= 0:
            interval = EIGHT
        out.append(
            FundingQuote(
                exchange="Bybit",
                base=_normalize_base(sym),
                symbol=sym,
                rate=_dec(fr),
                interval_hours=interval,
                mark_price=_dec(item.get("markPrice")),
                volume_24h_usd=_dec(item.get("turnover24h")),
                open_interest_usd=_dec(item.get("openInterestValue")),
                change_24h_pct=(_dec(item.get("price24hPcnt")) * HUNDRED).quantize(Decimal("0.01")),
            )
        )
    return out


def fetch_bitget() -> list[FundingQuote]:
    tickers_data = _request_json("https://api.bitget.com/api/v2/mix/market/tickers?productType=USDT-FUTURES")
    rates_data = _request_json("https://api.bitget.com/api/v2/mix/market/current-fund-rate?productType=USDT-FUTURES")
    interval_map: dict[str, Decimal] = {}
    for r in rates_data.get("data", []):
        sym = r.get("symbol", "")
        iv = _dec(r.get("fundingRateInterval"), "8")
        if sym and iv > 0:
            interval_map[sym] = iv

    out: list[FundingQuote] = []
    for item in tickers_data.get("data", []):
        sym = item.get("symbol", "")
        if not sym.endswith("USDT"):
            continue
        fr = item.get("fundingRate", "")
        if fr == "":
            continue
        mark_px = _dec(item.get("markPrice") or item.get("lastPr"))
        out.append(
            FundingQuote(
                exchange="Bitget",
                base=_normalize_base(sym),
                symbol=sym,
                rate=_dec(fr),
                interval_hours=interval_map.get(sym, EIGHT),
                mark_price=mark_px,
                volume_24h_usd=_dec(item.get("usdtVolume")),
                open_interest_usd=_dec(item.get("holdingAmount")) * mark_px,
                change_24h_pct=(_dec(item.get("change24h")) * HUNDRED).quantize(Decimal("0.01")),
            )
        )
    return out


def fetch_okx() -> list[FundingQuote]:
    funding_data = _request_json("https://www.okx.com/api/v5/public/funding-rate?instId=ANY")
    tickers_data = _request_json("https://www.okx.com/api/v5/market/tickers?instType=SWAP")

    px_map: dict[str, tuple[Decimal, Decimal]] = {}
    for t in tickers_data.get("data", []):
        inst = t.get("instId", "")
        if not inst.endswith("-USDT-SWAP"):
            continue
        last_px = _dec(t.get("last"))
        vol_ccy = _dec(t.get("volCcy24h"))
        px_map[inst] = (last_px, vol_ccy * last_px)

    out: list[FundingQuote] = []
    for item in funding_data.get("data", []):
        inst = item.get("instId", "")
        if not inst.endswith("-USDT-SWAP"):
            continue
        fr = item.get("fundingRate", "")
        if fr == "":
            continue
        t_cur = _dec(item.get("fundingTime"))
        t_next = _dec(item.get("nextFundingTime"))
        interval = EIGHT
        if t_next > t_cur > 0:
            hours = (t_next - t_cur) / Decimal("3600000")
            if Decimal("1") <= hours <= Decimal("24"):
                interval = hours
        mark_px, vol_usd = px_map.get(inst, (Decimal("0"), Decimal("0")))
        out.append(
            FundingQuote(
                exchange="OKX",
                base=_normalize_base(inst),
                symbol=inst,
                rate=_dec(fr),
                interval_hours=interval,
                mark_price=mark_px,
                volume_24h_usd=vol_usd,
            )
        )
    return out


def fetch_hyperliquid() -> list[FundingQuote]:
    data = _request_json("https://api.hyperliquid.xyz/info", body={"type": "metaAndAssetCtxs"})
    universe = data[0].get("universe", [])
    ctxs = data[1]
    out: list[FundingQuote] = []
    for meta, ctx in zip(universe, ctxs):
        name = meta.get("name", "")
        if not name or meta.get("isDelisted"):
            continue
        mark_px = _dec(ctx.get("markPx"))
        prev_px = _dec(ctx.get("prevDayPx"))
        oi_usd = _dec(ctx.get("openInterest")) * mark_px
        chg_pct = (
            ((mark_px - prev_px) / prev_px * HUNDRED).quantize(Decimal("0.01"))
            if prev_px > 0 and mark_px > 0
            else Decimal("0")
        )
        out.append(
            FundingQuote(
                exchange="Hyperliquid",
                base=_normalize_base(name),
                symbol=f"{name}-PERP",
                rate=_dec(ctx.get("funding")),
                interval_hours=Decimal("1"),
                mark_price=mark_px,
                volume_24h_usd=_dec(ctx.get("dayNtlVlm")),
                open_interest_usd=oi_usd,
                change_24h_pct=chg_pct,
            )
        )
    return out


def rank_hl_crowding(
    quotes: list[FundingQuote],
    min_volume_usd: Decimal = Decimal("3000000"),
    limit: int = 8,
) -> list[FundingQuote]:
    """Ranks liquid perpetuals by extreme funding/crowding magnitude (prefers Hyperliquid, falls back to all OI-enabled venues)."""
    hl = [
        q for q in quotes
        if q.exchange == "Hyperliquid"
        and q.volume_24h_usd >= min_volume_usd
        and q.mark_price > 0
    ]
    if hl:
        hl.sort(key=lambda q: (abs(q.apr_pct), q.open_interest_usd), reverse=True)
        return hl[:limit]

    # Fallback when Hyperliquid API is unavailable from the hosting region: use Bybit/Bitget live OI + funding crowding.
    best_by_base: dict[str, FundingQuote] = {}
    for q in quotes:
        if q.volume_24h_usd < min_volume_usd or q.mark_price <= 0 or q.open_interest_usd <= 0:
            continue
        prev = best_by_base.get(q.base)
        if prev is None or (abs(q.apr_pct), q.open_interest_usd) > (abs(prev.apr_pct), prev.open_interest_usd):
            best_by_base[q.base] = q
    ranked = sorted(best_by_base.values(), key=lambda q: (abs(q.apr_pct), q.open_interest_usd), reverse=True)
    return ranked[:limit]


def format_hl_crowding_line(rank: int, q: FundingQuote) -> str:
    crowd = "🔴 SHORT CROWD" if q.rate < 0 else "🟢 LONG CROWD"
    oi_m = (q.open_interest_usd / Decimal("1000000")).quantize(Decimal("0.1"))
    vol_m = (q.volume_24h_usd / Decimal("1000000")).quantize(Decimal("0.1"))
    apr_sign = "+" if q.apr_pct > 0 else ""
    chg_sign = "+" if q.change_24h_pct > 0 else ""
    return (
        f"<b>{rank}. {q.base}</b> ({q.exchange})  ·  <code>{apr_sign}{q.apr_pct}% APR</code>  ·  {crowd}\n"
        f"   OI <code>${oi_m}M</code> · 24h Vol <code>${vol_m}M</code> · 24h <code>{chg_sign}{q.change_24h_pct}%</code>"
    )


DEFAULT_EXCHANGES: dict[str, Callable[[], list[FundingQuote]]] = {
    "Bybit": fetch_bybit,
    "Bitget": fetch_bitget,
    "OKX": fetch_okx,
    "Hyperliquid": fetch_hyperliquid,
}


def scan_exchanges(
    exchanges: dict[str, Callable[[], list[FundingQuote]]] | None = None,
) -> tuple[list[FundingQuote], list[str]]:
    active = exchanges or DEFAULT_EXCHANGES
    quotes: list[FundingQuote] = []
    errors: list[str] = []

    with ThreadPoolExecutor(max_workers=len(active)) as pool:
        futs = {pool.submit(fn): name for name, fn in active.items()}
        for fut in as_completed(futs):
            name = futs[fut]
            try:
                quotes.extend(fut.result())
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{name}: {exc}")

    return quotes, errors


def rank_funding_spreads(
    quotes: list[FundingQuote],
    min_volume_usd: Decimal = Decimal("1000000"),
    limit: int = 15,
    max_abs_basis_pct: Decimal | None = None,
) -> list[FundingSpread]:
    """
    Find best long/short cross-exchange funding spreads.
    To collect positive net funding: go LONG on the lowest-funding venue and SHORT on the highest-funding venue.
    """
    by_base: dict[str, list[FundingQuote]] = {}
    for q in quotes:
        if q.volume_24h_usd < min_volume_usd:
            continue
        # Guard against mismatched 1000PEPE vs PEPE mark prices by keeping positive mark prices only
        if q.mark_price <= 0:
            continue
        by_base.setdefault(q.base, []).append(q)

    spreads: list[FundingSpread] = []
    for base, items in by_base.items():
        if len(items) < 2:
            continue
        # Ensure we only pair contracts trading on the same nominal scale (within 20% mark price)
        low_q = min(items, key=lambda q: q.apr_pct)
        high_q = max(items, key=lambda q: q.apr_pct)
        if low_q.exchange == high_q.exchange:
            continue
        ratio = high_q.mark_price / low_q.mark_price
        if ratio < Decimal("0.8") or ratio > Decimal("1.25"):
            continue

        spread_8h = (high_q.rate_8h_pct - low_q.rate_8h_pct).quantize(Decimal("0.0001"))
        spread_apr = (high_q.apr_pct - low_q.apr_pct).quantize(Decimal("0.01"))
        basis_pct = (((high_q.mark_price - low_q.mark_price) / low_q.mark_price) * HUNDRED).quantize(Decimal("0.01"))
        if max_abs_basis_pct is not None and abs(basis_pct) > max_abs_basis_pct:
            continue

        spreads.append(
            FundingSpread(
                base=base,
                long_exchange=low_q.exchange,
                long_rate_8h_pct=low_q.rate_8h_pct,
                long_apr_pct=low_q.apr_pct,
                long_mark=low_q.mark_price,
                short_exchange=high_q.exchange,
                short_rate_8h_pct=high_q.rate_8h_pct,
                short_apr_pct=high_q.apr_pct,
                short_mark=high_q.mark_price,
                spread_8h_pct=spread_8h,
                spread_apr_pct=spread_apr,
                price_basis_pct=basis_pct,
                min_volume_24h_usd=min(low_q.volume_24h_usd, high_q.volume_24h_usd),
            )
        )

    spreads.sort(key=lambda s: s.spread_apr_pct, reverse=True)
    return spreads[:limit]


def format_spread_line(idx: int, s: FundingSpread) -> str:
    vol_m = (s.min_volume_24h_usd / Decimal("1000000")).quantize(Decimal("0.1"))
    est_1k_8h = (s.spread_8h_pct * Decimal("10")).quantize(Decimal("0.01"))
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    badge = medals.get(idx, f"#{idx}")
    fire = "🔥 " if s.spread_apr_pct >= Decimal("200") else ""
    be_txt = f"~{s.breakeven_hours}h" if s.breakeven_hours is not None else "n/a"
    return (
        f"<blockquote>"
        f"{badge} <b>{s.base}</b>  ·  {s.basis_badge}  ·  {fire}<code>+{s.spread_apr_pct}% APR</code>  (<code>+{s.spread_8h_pct}%</code>/8h)\n"
        f"🟢 Long <b>{s.long_exchange}</b> <code>{s.long_rate_8h_pct}%</code>  |  🔴 Short <b>{s.short_exchange}</b> <code>{s.short_rate_8h_pct}%</code>\n"
        f"💵 <code>${est_1k_8h}</code>/8h per $1k  ·  ⏱ Fee BE <code>{be_txt}</code>  ·  📊 Basis <code>{s.price_basis_pct}%</code>  ·  💧 <code>${vol_m}M</code>"
        f"</blockquote>"
    )


if __name__ == "__main__":
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    all_quotes, errs = scan_exchanges()
    top = rank_funding_spreads(all_quotes, min_volume_usd=Decimal("1000000"), limit=10)
    print(f"[{ts}] Scanned {len(all_quotes)} perp contracts across 4 exchanges ({len(errs)} errors)")
    for e in errs:
        print("  ERR:", e)
    print("\nTop 10 Cross-Exchange Funding Spreads (min $1M 24h vol):")
    for i, item in enumerate(top, start=1):
        print(format_spread_line(i, item))
