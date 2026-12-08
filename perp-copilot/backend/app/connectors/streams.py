"""Public WebSocket streams: aggressive trades (for live CVD) and liquidation orders.

Binance: <sym>@aggTrade, <sym>@forceOrder (forceOrder pushes at most the latest
liquidation per symbol per 1000 ms, so it is a LOWER BOUND of real liquidations).
Bybit:   publicTrade.<SYM>, allLiquidation.<SYM>.
"""
from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable

import websockets

from app.connectors.base import Liquidation, Trade

log = logging.getLogger(__name__)

Event = tuple[str, str, Trade | Liquidation]  # (venue, symbol, event)


def parse_binance(msg: dict) -> list[Event]:
    data = msg.get("data", msg)
    et = data.get("e")
    if et == "aggTrade":
        # m == True -> buyer is the maker -> the aggressor SOLD
        t = Trade(ts=int(data["T"]), price=float(data["p"]), qty=float(data["q"]), aggressor="sell" if data["m"] else "buy")
        return [("binance", data["s"], t)]
    if et == "forceOrder":
        o = data["o"]
        # A forced SELL closes a LONG position.
        side = "long" if o["S"] == "SELL" else "short"
        qty = float(o.get("z") or o["q"])
        price = float(o.get("ap") or o["p"])
        return [("binance", o["s"], Liquidation("binance", o["s"], int(o["T"]), side, price, qty))]
    return []


def parse_bybit(msg: dict) -> list[Event]:
    topic = msg.get("topic", "")
    out: list[Event] = []
    if topic.startswith("publicTrade."):
        for d in msg.get("data", []):
            # S is the taker side
            out.append(("bybit", d["s"], Trade(int(d["T"]), float(d["p"]), float(d["v"]), "buy" if d["S"] == "Buy" else "sell")))
    elif topic.startswith("allLiquidation."):
        for d in msg.get("data", []):
            # Bybit: S == "Buy" means a LONG position was liquidated.
            side = "long" if d["S"] == "Buy" else "short"
            out.append(("bybit", d["s"], Liquidation("bybit", d["s"], int(d["T"]), side, float(d["p"]), float(d["v"]))))
    return out


async def _run(url: str, on_open: Callable, parser: Callable[[dict], list[Event]]) -> AsyncIterator[Event]:
    backoff = 1.0
    while True:
        try:
            async with websockets.connect(url, ping_interval=20, ping_timeout=20, max_size=2**22) as ws:
                await on_open(ws)
                backoff = 1.0
                async for raw in ws:
                    try:
                        for ev in parser(json.loads(raw)):
                            yield ev
                    except (KeyError, ValueError) as e:  # malformed message: skip, never crash the stream
                        log.warning("stream parse error: %s", e)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # network errors -> reconnect with backoff
            log.warning("stream %s disconnected: %s (retry in %.0fs)", url, e, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60)


def binance_stream(ws_url: str, symbols: list[str]) -> AsyncIterator[Event]:
    streams = "/".join(f"{s.lower()}@aggTrade/{s.lower()}@forceOrder" for s in symbols)

    async def on_open(ws):
        return None

    return _run(f"{ws_url}?streams={streams}", on_open, parse_binance)


def bybit_stream(ws_url: str, symbols: list[str]) -> AsyncIterator[Event]:
    args = [f"publicTrade.{s}" for s in symbols] + [f"allLiquidation.{s}" for s in symbols]

    async def on_open(ws):
        await ws.send(json.dumps({"op": "subscribe", "args": args}))

    return _run(ws_url, on_open, parse_bybit)
