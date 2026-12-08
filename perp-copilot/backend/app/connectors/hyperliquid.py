"""Hyperliquid (on-chain perp DEX) — public `info` endpoint only.

The `exchange` endpoint (which places orders and requires a wallet signature) is
intentionally never used.
"""
from __future__ import annotations

import time

from app.connectors.base import TIMEFRAME_SECONDS, Candles, FundingPoint, HttpConnector, OrderBook, Ticker


class Hyperliquid(HttpConnector):
    venue = "hyperliquid"

    async def _info(self, body: dict):
        return await self._post("/info", body)

    async def candles(self, symbol: str, timeframe: str, limit: int = 500) -> Candles:
        end = int(time.time() * 1000)
        start = end - TIMEFRAME_SECONDS[timeframe] * 1000 * limit
        rows = await self._info(
            {"type": "candleSnapshot", "req": {"coin": symbol, "interval": timeframe, "startTime": start, "endTime": end}}
        )
        c = Candles(venue=self.venue, symbol=symbol, timeframe=timeframe, taker_buy=None)
        for r in rows:
            c.time.append(int(r["t"]))
            c.open.append(float(r["o"]))
            c.high.append(float(r["h"]))
            c.low.append(float(r["l"]))
            c.close.append(float(r["c"]))
            c.volume.append(float(r["v"]))
        return c

    async def all_contexts(self) -> dict[str, dict]:
        meta, ctxs = await self._info({"type": "metaAndAssetCtxs"})
        return {u["name"]: ctx for u, ctx in zip(meta["universe"], ctxs)}

    async def ticker(self, symbol: str) -> Ticker:
        ctx = (await self.all_contexts())[symbol]
        return ticker_from_ctx(symbol, ctx)

    async def orderbook(self, symbol: str, limit: int = 0) -> OrderBook:
        d = await self._info({"type": "l2Book", "coin": symbol})
        bids, asks = d["levels"]
        return OrderBook(
            venue=self.venue,
            symbol=symbol,
            bids=[(float(x["px"]), float(x["sz"])) for x in bids],
            asks=[(float(x["px"]), float(x["sz"])) for x in asks],
            ts=int(d.get("time") or time.time() * 1000),
        )

    async def funding_history(self, symbol: str, limit: int = 100) -> list[FundingPoint]:
        start = int(time.time() * 1000) - limit * 3600 * 1000  # hourly funding
        rows = await self._info({"type": "fundingHistory", "coin": symbol, "startTime": start})
        return [FundingPoint(int(r["time"]), float(r["fundingRate"])) for r in rows]


def ticker_from_ctx(symbol: str, ctx: dict) -> Ticker:
    mark = float(ctx["markPx"])
    prev = float(ctx["prevDayPx"]) if ctx.get("prevDayPx") else None
    mid = float(ctx["midPx"]) if ctx.get("midPx") else mark
    return Ticker(
        venue="hyperliquid",
        symbol=symbol,
        market="perp",
        last=mid,
        mark=mark,
        index=float(ctx["oraclePx"]) if ctx.get("oraclePx") else None,
        change_24h_pct=((mark / prev - 1) * 100) if prev else None,
        volume_24h_base=float(ctx["dayBaseVlm"]) if ctx.get("dayBaseVlm") else None,
        volume_24h_quote=float(ctx["dayNtlVlm"]) if ctx.get("dayNtlVlm") else None,
        funding_rate=float(ctx["funding"]),
        funding_interval_h=1.0,  # Hyperliquid pays funding hourly
        next_funding_ms=None,
        open_interest=float(ctx["openInterest"]),
        ts=int(time.time() * 1000),
    )
