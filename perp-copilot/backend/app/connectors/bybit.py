"""Bybit v5 linear perpetuals — public market data endpoints only."""
from __future__ import annotations

import time

from app.connectors.base import Candles, ConnectorError, FundingPoint, HttpConnector, OIPoint, OrderBook, Ticker

INTERVALS = {"1m": "1", "5m": "5", "15m": "15", "1h": "60", "4h": "240", "1d": "D"}
OI_INTERVALS = {"5m": "5min", "15m": "15min", "30m": "30min", "1h": "1h", "4h": "4h", "1d": "1d"}


class BybitLinear(HttpConnector):
    venue = "bybit"

    async def _v5(self, path: str, params: dict) -> dict:
        d = await self._get(path, {"category": "linear", **params})
        if d.get("retCode") != 0:
            raise ConnectorError(f"bybit {path}: {d.get('retMsg')}")
        return d["result"]

    async def candles(self, symbol: str, timeframe: str, limit: int = 500) -> Candles:
        res = await self._v5("/v5/market/kline", {"symbol": symbol, "interval": INTERVALS[timeframe], "limit": min(limit, 1000)})
        return parse_klines(res["list"], symbol, timeframe)

    async def ticker(self, symbol: str) -> Ticker:
        res = await self._v5("/v5/market/tickers", {"symbol": symbol})
        t = res["list"][0]
        return Ticker(
            venue=self.venue,
            symbol=symbol,
            market="perp",
            last=float(t["lastPrice"]),
            mark=float(t["markPrice"]),
            index=float(t["indexPrice"]) if t.get("indexPrice") else None,
            change_24h_pct=float(t["price24hPcnt"]) * 100,
            volume_24h_base=float(t["volume24h"]),
            volume_24h_quote=float(t["turnover24h"]),
            funding_rate=float(t["fundingRate"]) if t.get("fundingRate") else None,
            funding_interval_h=float(t["fundingIntervalHour"]) if t.get("fundingIntervalHour") else 8.0,
            next_funding_ms=int(t["nextFundingTime"]) if t.get("nextFundingTime") else None,
            open_interest=float(t["openInterest"]),
            ts=int(time.time() * 1000),
        )

    async def orderbook(self, symbol: str, limit: int = 200) -> OrderBook:
        res = await self._v5("/v5/market/orderbook", {"symbol": symbol, "limit": limit})
        return OrderBook(
            venue=self.venue,
            symbol=symbol,
            bids=[(float(p), float(q)) for p, q in res["b"]],
            asks=[(float(p), float(q)) for p, q in res["a"]],
            ts=int(res.get("ts") or time.time() * 1000),
        )

    async def open_interest_history(self, symbol: str, period: str = "5m", limit: int = 200) -> list[OIPoint]:
        res = await self._v5(
            "/v5/market/open-interest", {"symbol": symbol, "intervalTime": OI_INTERVALS[period], "limit": limit}
        )
        pts = [OIPoint(int(r["timestamp"]), float(r["openInterest"])) for r in res["list"]]
        return sorted(pts, key=lambda p: p.ts)

    async def funding_history(self, symbol: str, limit: int = 100) -> list[FundingPoint]:
        res = await self._v5("/v5/market/funding/history", {"symbol": symbol, "limit": limit})
        pts = [FundingPoint(int(r["fundingRateTimestamp"]), float(r["fundingRate"])) for r in res["list"]]
        return sorted(pts, key=lambda p: p.ts)


def parse_klines(rows: list[list], symbol: str, timeframe: str) -> Candles:
    # Bybit returns newest first; no taker-buy volume in klines.
    c = Candles(venue="bybit", symbol=symbol, timeframe=timeframe, taker_buy=None)
    for r in sorted(rows, key=lambda r: int(r[0])):
        c.time.append(int(r[0]))
        c.open.append(float(r[1]))
        c.high.append(float(r[2]))
        c.low.append(float(r[3]))
        c.close.append(float(r[4]))
        c.volume.append(float(r[5]))
    return c
