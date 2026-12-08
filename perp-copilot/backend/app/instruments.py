"""Instrument registry: maps a canonical key (SOL-USDT-PERP) to each venue's symbol.

Every data point carries a venue and a market type so that volumes from different
sources are never mixed silently.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Market(StrEnum):
    PERP = "perp"
    SPOT = "spot"
    ONCHAIN = "onchain"


class VenueKind(StrEnum):
    CEX = "cex"
    DEX = "dex"


VENUE_KIND = {"binance": VenueKind.CEX, "bybit": VenueKind.CEX, "hyperliquid": VenueKind.DEX}


@dataclass(frozen=True)
class Instrument:
    key: str
    base: str
    quote: str

    @classmethod
    def parse(cls, key: str) -> "Instrument":
        parts = key.upper().split("-")
        if len(parts) != 3 or parts[2] != "PERP":
            raise ValueError(f"invalid instrument key {key!r}, expected BASE-QUOTE-PERP")
        return cls(key=key.upper(), base=parts[0], quote=parts[1])

    def symbol(self, venue: str) -> str | None:
        """Venue-specific symbol, or None if the venue does not list this contract."""
        if venue == "binance":
            return f"{self.base}{self.quote}"  # USDT-M and USDC-M both live on fapi
        if venue == "bybit":
            # Bybit USDC perpetuals are named e.g. SOLPERP.
            return f"{self.base}PERP" if self.quote == "USDC" else f"{self.base}{self.quote}"
        if venue == "hyperliquid":
            # Hyperliquid perps are USDC-margined and keyed by coin name.
            return self.base if self.quote == "USDC" else None
        return None

    @property
    def label(self) -> str:
        return f"{self.base} / {self.quote} PERPETUAL"
