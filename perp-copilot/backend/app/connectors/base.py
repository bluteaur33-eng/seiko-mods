"""Normalised market-data types and the read-only connector interface.

SAFETY: connectors only call PUBLIC market-data endpoints. There is no request
signing, no API key handling and no order endpoint anywhere in this package.
tests/test_no_execution.py enforces it.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import asdict, dataclass, field
from typing import Any

import httpx

log = logging.getLogger(__name__)

TIMEFRAME_SECONDS = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}


@dataclass
class Candles:
    """Column-oriented OHLCV. taker_buy is None when the venue does not publish it."""

    venue: str
    symbol: str
    timeframe: str
    time: list[int] = field(default_factory=list)  # open time, ms
    open: list[float] = field(default_factory=list)
    high: list[float] = field(default_factory=list)
    low: list[float] = field(default_factory=list)
    close: list[float] = field(default_factory=list)
    volume: list[float] = field(default_factory=list)  # base units
    taker_buy: list[float] | None = None  # aggressive buy volume, base units

    def __len__(self) -> int:
        return len(self.close)


@dataclass
class Ticker:
    venue: str
    symbol: str
    market: str  # perp
    last: float
    mark: float | None
    index: float | None
    change_24h_pct: float | None
    volume_24h_base: float | None
    volume_24h_quote: float | None
    funding_rate: float | None  # per funding interval (decimal, e.g. 0.0001 = 0.01%)
    funding_interval_h: float | None
    next_funding_ms: int | None
    open_interest: float | None  # base units
    ts: int

    def dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OrderBook:
    venue: str
    symbol: str
    bids: list[tuple[float, float]]  # price, size (base), best first
    asks: list[tuple[float, float]]
    ts: int


@dataclass
class OIPoint:
    ts: int
    open_interest: float  # base units
    value_usd: float | None = None


@dataclass
class FundingPoint:
    ts: int
    rate: float


@dataclass
class Trade:
    ts: int
    price: float
    qty: float
    aggressor: str  # "buy" | "sell"


@dataclass
class Liquidation:
    venue: str
    symbol: str
    ts: int
    side: str  # "long" (a long was liquidated) | "short"
    price: float
    qty: float


class ConnectorError(Exception):
    pass


class HttpConnector:
    venue: str = "base"

    def __init__(self, base_url: str, client: httpx.AsyncClient | None = None, timeout: float = 10.0) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = client or httpx.AsyncClient(timeout=timeout, headers={"User-Agent": "perp-copilot/1.0"})

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return await self._request("GET", path, params=params)

    async def _post(self, path: str, body: dict[str, Any]) -> Any:
        return await self._request("POST", path, json=body)

    async def _request(self, method: str, path: str, **kw: Any) -> Any:
        delay = 0.5
        for attempt in range(3):
            try:
                r = await self._client.request(method, f"{self.base_url}{path}", **kw)
                if r.status_code == 429 or r.status_code >= 500:
                    raise ConnectorError(f"{self.venue} {path} -> HTTP {r.status_code}")
                if r.status_code == 451 or r.status_code == 403:
                    raise ConnectorError(f"{self.venue} refused access from this server location (HTTP {r.status_code})")
                r.raise_for_status()
                return r.json()
            except (httpx.TransportError, ConnectorError) as e:
                if attempt == 2 or "refused access" in str(e):
                    raise ConnectorError(str(e)) from e
                await asyncio.sleep(delay)
                delay *= 2
        raise ConnectorError("unreachable")

    async def aclose(self) -> None:
        await self._client.aclose()
