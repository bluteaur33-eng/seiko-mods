import json

import httpx
import pytest

from app.connectors.binance import BinanceFutures
from app.connectors.bybit import BybitLinear
from app.connectors.hyperliquid import Hyperliquid
from app.connectors.streams import parse_binance, parse_bybit
from app.instruments import Instrument
from tests.fixtures import payloads as P


def transport(routes):
    def handler(req: httpx.Request):
        key = req.url.path if req.method == "GET" else (req.url.path, json.loads(req.content)["type"])
        assert key in routes, f"unexpected call {key}"
        return httpx.Response(200, json=routes[key])
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_binance_ticker_and_candles():
    c = BinanceFutures("https://fapi", transport({
        "/fapi/v1/ticker/24hr": P.BINANCE_24H, "/fapi/v1/premiumIndex": P.BINANCE_PREMIUM,
        "/fapi/v1/openInterest": P.BINANCE_OI, "/fapi/v1/klines": P.BINANCE_KLINES, "/fapi/v1/depth": P.BINANCE_DEPTH,
    }))
    t = await c.ticker("SOLUSDT")
    assert t.last == 226.2 and t.funding_rate == 0.0001 and t.open_interest == 9876543.21 and t.market == "perp"
    k = await c.candles("SOLUSDT", "15m")
    assert k.close == [225.6, 226.2] and k.taker_buy == [8000.5, 10500.0]
    b = await c.orderbook("SOLUSDT")
    assert b.bids[0] == (226.19, 120.5) and b.asks[0][0] > b.bids[0][0]


async def test_bybit_sorted_and_no_taker():
    c = BybitLinear("https://bybit", transport({"/v5/market/kline": P.BYBIT_KLINES, "/v5/market/tickers": P.BYBIT_TICKERS}))
    k = await c.candles("SOLUSDT", "15m")
    assert k.time[0] < k.time[1] and k.taker_buy is None
    t = await c.ticker("SOLUSDT")
    assert abs(t.change_24h_pct - 2.1454) < 1e-9 and t.funding_interval_h == 8


async def test_hyperliquid_ctx():
    c = Hyperliquid("https://hl", transport({("/info", "metaAndAssetCtxs"): P.HL_META_CTX, ("/info", "l2Book"): P.HL_L2}))
    t = await c.ticker("SOL")
    assert t.mark == 226.1 and t.funding_interval_h == 1.0 and t.open_interest == 3456789.12
    b = await c.orderbook("SOL")
    assert b.bids[0] == (226.10, 500.0)


async def test_http_error_raises_connector_error():
    from app.connectors.base import ConnectorError
    cli = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(451, json={})))
    with pytest.raises(ConnectorError, match="refused access"):
        await BinanceFutures("https://fapi", cli).ticker("SOLUSDT")


def test_stream_parsers():
    (_, _, t), = parse_binance(P.BINANCE_WS_AGG)
    assert t.aggressor == "sell"  # buyer is maker -> aggressive seller
    (_, _, liq), = parse_binance(P.BINANCE_WS_LIQ)
    assert liq.side == "long" and liq.price == 225.10
    (_, _, bt), = parse_bybit(P.BYBIT_WS_TRADE)
    assert bt.aggressor == "buy"
    (_, _, bl), = parse_bybit(P.BYBIT_WS_LIQ)
    assert bl.side == "short"


def test_instrument_symbols():
    i = Instrument.parse("SOL-USDC-PERP")
    assert i.symbol("binance") == "SOLUSDC" and i.symbol("bybit") == "SOLPERP" and i.symbol("hyperliquid") == "SOL"
    assert Instrument.parse("SOL-USDT-PERP").symbol("hyperliquid") is None
