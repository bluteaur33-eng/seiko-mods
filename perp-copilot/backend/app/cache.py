"""Small cache/pub-sub abstraction: Redis in production, in-memory for tests."""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Any, Protocol


class Cache(Protocol):
    async def get_json(self, key: str) -> Any: ...
    async def set_json(self, key: str, value: Any, ttl: int | None = None) -> None: ...
    async def incr(self, key: str, ttl: int) -> int: ...
    async def delete(self, key: str) -> None: ...
    async def set_if_absent(self, key: str, ttl: int) -> bool: ...
    async def publish(self, channel: str, message: Any) -> None: ...
    def subscribe(self, channel: str) -> AsyncIterator[Any]: ...
    async def close(self) -> None: ...


class RedisCache:
    def __init__(self, url: str) -> None:
        from redis import asyncio as aioredis

        self._r = aioredis.from_url(url, decode_responses=True)

    async def get_json(self, key: str) -> Any:
        raw = await self._r.get(key)
        return json.loads(raw) if raw else None

    async def set_json(self, key: str, value: Any, ttl: int | None = None) -> None:
        await self._r.set(key, json.dumps(value, default=str), ex=ttl)

    async def incr(self, key: str, ttl: int) -> int:
        async with self._r.pipeline() as p:
            p.incr(key)
            p.expire(key, ttl, nx=True)
            n, _ = await p.execute()
        return int(n)

    async def delete(self, key: str) -> None:
        await self._r.delete(key)

    async def set_if_absent(self, key: str, ttl: int) -> bool:
        return bool(await self._r.set(key, "1", ex=ttl, nx=True))

    async def publish(self, channel: str, message: Any) -> None:
        await self._r.publish(channel, json.dumps(message, default=str))

    async def subscribe(self, channel: str) -> AsyncIterator[Any]:  # type: ignore[override]
        pubsub = self._r.pubsub()
        await pubsub.subscribe(channel)
        try:
            async for msg in pubsub.listen():
                if msg.get("type") == "message":
                    yield json.loads(msg["data"])
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()

    async def close(self) -> None:
        await self._r.aclose()


class MemoryCache:
    def __init__(self) -> None:
        self._data: dict[str, tuple[Any, float | None]] = {}
        self._subs: dict[str, list[asyncio.Queue[Any]]] = {}

    def _alive(self, key: str) -> bool:
        item = self._data.get(key)
        if item is None:
            return False
        if item[1] is not None and item[1] < time.monotonic():
            del self._data[key]
            return False
        return True

    async def get_json(self, key: str) -> Any:
        return json.loads(json.dumps(self._data[key][0], default=str)) if self._alive(key) else None

    async def set_json(self, key: str, value: Any, ttl: int | None = None) -> None:
        self._data[key] = (value, time.monotonic() + ttl if ttl else None)

    async def incr(self, key: str, ttl: int) -> int:
        n = (self._data[key][0] if self._alive(key) else 0) + 1
        exp = self._data[key][1] if self._alive(key) else time.monotonic() + ttl
        self._data[key] = (n, exp)
        return n

    async def delete(self, key: str) -> None:
        self._data.pop(key, None)

    async def set_if_absent(self, key: str, ttl: int) -> bool:
        if self._alive(key):
            return False
        self._data[key] = ("1", time.monotonic() + ttl)
        return True

    async def publish(self, channel: str, message: Any) -> None:
        for q in self._subs.get(channel, []):
            q.put_nowait(message)

    async def subscribe(self, channel: str) -> AsyncIterator[Any]:  # type: ignore[override]
        q: asyncio.Queue[Any] = asyncio.Queue()
        self._subs.setdefault(channel, []).append(q)
        try:
            while True:
                yield await q.get()
        finally:
            self._subs[channel].remove(q)

    async def close(self) -> None:
        return None


_cache: Cache | None = None


def set_cache(cache: Cache) -> None:
    global _cache
    _cache = cache


def get_cache() -> Cache:
    if _cache is None:
        raise RuntimeError("cache not initialised")
    return _cache


# Key helpers -----------------------------------------------------------------
def k_ticker(instrument: str, venue: str) -> str:
    return f"ticker:{instrument}:{venue}"


def k_analysis(instrument: str) -> str:
    return f"analysis:{instrument}"


def k_orderbook(instrument: str) -> str:
    return f"orderbook:{instrument}"


def k_flow(instrument: str) -> str:
    return f"flow:{instrument}"


def k_derivs(instrument: str) -> str:
    return f"derivs:{instrument}"


CH_LIVE = "live"
