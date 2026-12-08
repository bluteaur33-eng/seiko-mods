"""Binance USDⓈ-M Futures — public market data endpoints only."""
from __future__ import annotations

import time

from app.connectors.base import Candles, FundingPoint, HttpConnector, OIPoint, OrderBook, Ticker

OI_PERIODS = {"5m", "15m", "30m", "1h", "2h", "4h", "6h", "12h", "1d"}


class BinanceFutures(HttpConnector):
    venue = "binance"

    async def candles(self, symbol: str, timeframe: str, limit: int = 500) -> Candles:
        rows = await self._get("/fapi/v1/klines", {"symbol": symbol, "interval": timeframe, "limit": limit})
        return parse_klines(rows, symbol, timeframe)

    async def ticker(self, symbol: str) -> Ticker:
        t24 = await self._get("/fapi/v1/ticker/24hr", {"symbol": symbol})
        prem = await self._get("/fapi/v1/premiumIndex", {"symbol": symbol})
        oi = await self._get("/fapi/v1/openInterest", {"symbol": symbol})
        return Ticker(
            venue=self.venue,
            symbol=symbol,
            market="perp",
            last=float(t24["lastPrice"]),
            mark=float(prem["markPrice"]),
            index=float(prem["indexPrice"]),
            change_24h_pct=float(t24["priceChangePercent"]),
            volume_24h_base=float(t24["volume"]),
            volume_24h_quote=float(t24["quoteVolume"]),
            funding_rate=float(prem["lastFundingRate"]),
            funding_interval_h=8.0,  # default; some symbols differ (see /fapi/v1/fundingInfo)
            next_funding_ms=int(prem["nextFundingTime"]),
            open_interest=float(oi["openInterest"]),
            ts=int(time.time() * 1000),
        )

    async def orderbook(self, symbol: str, limit: int = 500) -> OrderBook:
        d = await self._get("/fapi/v1/depth", {"symbol": symbol, "limit": limit})
        return OrderBook(
            venue=self.venue,
            symbol=symbol,
            bids=[(float(p), float(q)) for p, q in d["bids"]],
            asks=[(float(p), float(q)) for p, q in d["asks"]],
            ts=int(d.get("T") or d.get("E") or time.time() * 1000),
        )

    async def open_interest_history(self, symbol: str, period: str = "5m", limit: int = 288) -> list[OIPoint]:
        if period not in OI_PERIODS:
            raise ValueError(period)
        rows = await self._get("/futures/data/openInterestHist", {"symbol": symbol, "period": period, "limit": limit})
        return [OIPoint(int(r["timestamp"]), float(r["sumOpenInterest"]), float(r["sumOpenInterestValue"])) for r in rows]

    async def funding_history(self, symbol: str, limit: int = 100) -> list[FundingPoint]:
        rows = await self._get("/fapi/v1/fundingRate", {"symbol": symbol, "limit": limit})
        return [FundingPoint(int(r["fundingTime"]), float(r["fundingRate"])) for r in rows]

    async def long_short_ratio(self, symbol: str, period: str = "5m", limit: int = 30) -> list[dict]:
        """Global long/short account ratio (share of ACCOUNTS, not of volume)."""
        rows = await self._get(
            "/futures/data/globalLongShortAccountRatio", {"symbol": symbol, "period": period, "limit": limit}
        )
        return [
            {"ts": int(r["timestamp"]), "ratio": float(r["longShortRatio"]), "long": float(r["longAccount"])}
            for r in rows
        ]


def parse_klines(rows: list[list], symbol: str, timeframe: str) -> Candles:
    c = Candles(venue="binance", symbol=symbol, timeframe=timeframe, taker_buy=[])
    for r in rows:
        c.time.append(int(r[0]))
        c.open.append(float(r[1]))
        c.high.append(float(r[2]))
        c.low.append(float(r[3]))
        c.close.append(float(r[4]))
        c.volume.append(float(r[5]))
        c.taker_buy.append(float(r[9]))  # type: ignore[union-attr]
    return c
