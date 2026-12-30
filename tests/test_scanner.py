import unittest
from decimal import Decimal

from scanner import (
    CLEAN_MAX_BASIS_PCT,
    FundingQuote,
    format_hl_crowding_line,
    format_spread_line,
    rank_funding_spreads,
    rank_hl_crowding,
)


class TestPerpFundingScanner(unittest.TestCase):
    def test_normalizes_1h_4h_8h_intervals_and_filters_illiquid(self) -> None:
        quotes = [
            FundingQuote("Hyperliquid", "SOL", "SOL-PERP", Decimal("0.0001"), Decimal("1"), Decimal("150"), Decimal("20000000")),
            FundingQuote("Bybit", "SOL", "SOLUSDT", Decimal("0.0002"), Decimal("8"), Decimal("150.10"), Decimal("50000000")),
            FundingQuote("Bitget", "SOL", "SOLUSDT", Decimal("0.0003"), Decimal("4"), Decimal("150.20"), Decimal("30000000")),
            # Illiquid contract should be ignored
            FundingQuote("OKX", "SOL", "SOL-USDT-SWAP", Decimal("-0.01"), Decimal("8"), Decimal("150"), Decimal("100000")),
        ]
        # 1h 0.0001 => 0.0800% / 8h; 8h 0.0002 => 0.0200% / 8h; 4h 0.0003 => 0.0600% / 8h
        self.assertEqual(quotes[0].rate_8h_pct, Decimal("0.0800"))
        self.assertEqual(quotes[1].rate_8h_pct, Decimal("0.0200"))
        self.assertEqual(quotes[2].rate_8h_pct, Decimal("0.0600"))

        spreads = rank_funding_spreads(quotes, min_volume_usd=Decimal("1000000"), limit=5)
        self.assertEqual(len(spreads), 1)
        s = spreads[0]
        self.assertEqual(s.long_exchange, "Bybit")
        self.assertEqual(s.short_exchange, "Hyperliquid")
        self.assertEqual(s.spread_8h_pct, Decimal("0.0600"))
        self.assertEqual(s.basis_status, "CLEAN")
        self.assertIsNotNone(s.breakeven_hours)
        self.assertIn("CLEAN", format_spread_line(1, s))

    def test_basis_trap_filtering_and_clean_mode(self) -> None:
        quotes = [
            # Clean spread (~0.1% basis)
            FundingQuote("OKX", "ARB", "ARB-USDT-SWAP", Decimal("-0.0005"), Decimal("8"), Decimal("1.000"), Decimal("5000000")),
            FundingQuote("Bybit", "ARB", "ARBUSDT", Decimal("0.0005"), Decimal("8"), Decimal("1.001"), Decimal("5000000")),
            # Basis trap (3% mark price divergence)
            FundingQuote("Bitget", "TRAP", "TRAPUSDT", Decimal("-0.0020"), Decimal("8"), Decimal("1.000"), Decimal("5000000")),
            FundingQuote("Bybit", "TRAP", "TRAPUSDT", Decimal("0.0020"), Decimal("8"), Decimal("1.030"), Decimal("5000000")),
        ]
        all_sp = rank_funding_spreads(quotes, limit=5)
        self.assertEqual([s.base for s in all_sp], ["TRAP", "ARB"])
        self.assertEqual(all_sp[0].basis_status, "TRAP")
        self.assertEqual(all_sp[1].basis_status, "CLEAN")

        clean_sp = rank_funding_spreads(quotes, limit=5, max_abs_basis_pct=CLEAN_MAX_BASIS_PCT)
        self.assertEqual([s.base for s in clean_sp], ["ARB"])

    def test_oi_crowding_prefers_hyperliquid_and_falls_back_cleanly(self) -> None:
        hl_quotes = [
            FundingQuote("Hyperliquid", "STRK", "STRK-PERP", Decimal("-0.00012"), Decimal("1"), Decimal("0.06"), Decimal("15000000"), Decimal("18000000"), Decimal("6.5")),
            FundingQuote("Bybit", "STRK", "STRKUSDT", Decimal("-0.0050"), Decimal("8"), Decimal("0.06"), Decimal("25000000"), Decimal("40000000"), Decimal("6.2")),
        ]
        top_hl = rank_hl_crowding(hl_quotes, limit=3)
        self.assertEqual(len(top_hl), 1)
        self.assertEqual(top_hl[0].exchange, "Hyperliquid")
        self.assertIn("SHORT CROWD", format_hl_crowding_line(1, top_hl[0]))

        # Fallback when Hyperliquid is absent
        cex_only = [q for q in hl_quotes if q.exchange != "Hyperliquid"]
        top_fb = rank_hl_crowding(cex_only, limit=3)
        self.assertEqual(len(top_fb), 1)
        self.assertEqual(top_fb[0].exchange, "Bybit")


if __name__ == "__main__":
    unittest.main()
