from __future__ import annotations

import httpx

from app.config import Settings
from app.connectors.binance import BinanceFutures
from app.connectors.bybit import BybitLinear
from app.connectors.hyperliquid import Hyperliquid


def build_connectors(settings: Settings, client: httpx.AsyncClient | None = None) -> dict:
    out: dict = {}
    if "binance" in settings.enabled_venues:
        out["binance"] = BinanceFutures(settings.binance_fapi_url, client)
    if "bybit" in settings.enabled_venues:
        out["bybit"] = BybitLinear(settings.bybit_api_url, client)
    if "hyperliquid" in settings.enabled_venues:
        out["hyperliquid"] = Hyperliquid(settings.hyperliquid_api_url, client)
    return out
