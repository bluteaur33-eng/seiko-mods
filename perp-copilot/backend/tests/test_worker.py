"""End-to-end worker run against a mocked Binance API (real payload format, synthetic values)."""
import time

import httpx
import pytest
from sqlalchemy import select

from app import db as dbm
from app.cache import MemoryCache, k_analysis, k_derivs, k_orderbook, k_ticker, set_cache
from app.config import Settings
from app.connectors.base import TIMEFRAME_SECONDS
from app.models import Signal
from app.worker.main import Worker
from tests.conftest import make_candles
from tests.fixtures import payloads as P


def binance_mock():
    series = {tf: make_candles(tf, 500, 0.25, 0.5, seed=i, sec=TIMEFRAME_SECONDS[tf]) for i, tf in enumerate(TIMEFRAME_SECONDS)}

    def handler(req: httpx.Request):
        path, q = req.url.path, dict(req.url.params)
        if path == "/fapi/v1/klines":
            c = series[q["interval"]]
            rows = [[c.time[i], str(c.open[i]), str(c.high[i]), str(c.low[i]), str(c.close[i]), str(c.volume[i]), c.time[i] + 1,
                     "0", 10, str(c.taker_buy[i]), "0", "0"] for i in range(len(c))]
            return httpx.Response(200, json=rows)
        if path == "/fapi/v1/openInterestHist" or path == "/futures/data/openInterestHist":
            now = int(time.time() * 1000)
            return httpx.Response(200, json=[{"sumOpenInterest": str(9e6 * (1 + i * 0.0002)), "sumOpenInterestValue": "1", "timestamp": now - (288 - i) * 300_000} for i in range(288)])
        if path == "/fapi/v1/fundingRate":
            return httpx.Response(200, json=[{"fundingTime": i, "fundingRate": "0.0001"} for i in range(100)])
        if path == "/futures/data/globalLongShortAccountRatio":
            return httpx.Response(200, json=[{"timestamp": 1, "longShortRatio": "1.8", "longAccount": "0.64"}])
        fixed = {"/fapi/v1/ticker/24hr": P.BINANCE_24H, "/fapi/v1/premiumIndex": P.BINANCE_PREMIUM,
                 "/fapi/v1/openInterest": P.BINANCE_OI, "/fapi/v1/depth": P.BINANCE_DEPTH}
        return httpx.Response(200, json=fixed[path])

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.fixture
async def worker(tmp_path):
    dbm.init_engine(f"sqlite+aiosqlite:///{tmp_path}/w.db")
    await dbm.create_all()
    cache = MemoryCache()
    set_cache(cache)
    s = Settings(jwt_secret="x" * 40, watchlist=["SOL-USDT-PERP"], enabled_venues=["binance"], news_feeds=[])
    async with binance_mock() as http:
        yield Worker(s, cache, http)
    await dbm.dispose()


async def test_full_cycle(worker):
    await worker.tickers()
    t = await worker.cache.get_json(k_ticker("SOL-USDT-PERP", "binance"))
    assert t["last"] == 226.2 and t["venue"] == "binance" and t["market"] == "perp" and t["basis_pct"] is not None
    await worker.orderbooks()
    assert (await worker.cache.get_json(k_orderbook("SOL-USDT-PERP")))["available"]
    await worker.analysis()  # first pass fills candles for derivatives price lookup
    await worker.derivatives()
    d = await worker.cache.get_json(k_derivs("SOL-USDT-PERP"))
    assert d["oi"]["available"] and d["oi_source"] == "binance perp" and d["funding"]["by_venue"]["binance"]["rate"] == 0.0001
    await worker.analysis()
    a = await worker.cache.get_json(k_analysis("SOL-USDT-PERP"))
    assert a["data_sources"]["candles"] == "binance perp klines"
    assert "open_interest" not in a["scores"]["missing_components"]
    async with dbm.sessionmaker()() as db:
        sigs = (await db.execute(select(Signal))).scalars().all()
    assert len(sigs) == len(a["signals"])
    for s in sigs:
        assert s.direction == "LONG"  # strongly trending-up mock market
    await worker.paper_step()
