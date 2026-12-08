
from app.analysis import engine
from app.analysis.orderflow import TradeFlow, WallTracker, absorption, book_metrics
from app.connectors.base import Liquidation, OrderBook, Trade
from tests.conftest import make_candles

TFS = (("5m", 300), ("15m", 900), ("1h", 3600), ("4h", 14400))


def run(drift, seed=1):
    cs = {tf: make_candles(tf, 400, drift * (1 + i * 0.2), 0.6, seed + i, sec=s) for i, (tf, s) in enumerate(TFS)}
    return engine.run("SOL-USDT-PERP", "binance", cs), cs


def check_signal_invariants(sig, cs):
    s = 1 if sig["direction"] == "LONG" else -1
    entry = (sig["entry_low"] + sig["entry_high"]) / 2
    assert sig["entry_low"] <= sig["entry_high"]
    assert (entry - sig["stop_loss"]) * s > 0, "stop on the wrong side"
    tps = sig["take_profits"]
    assert all((tp - entry) * s > 0 for tp in tps), "TP on the wrong side"
    assert tps == sorted(tps, key=lambda x: x * s), "TPs not ordered"
    assert sig["risk_reward"][1] >= 1.5
    assert sig["status"] in ("WATCH", "SETUP", "CONFIRMED")
    assert sig["invalidation"] and isinstance(sig["contradictions"], list)
    lo = min(min(c.low) for c in cs.values()); hi = max(max(c.high) for c in cs.values())
    rng = hi - lo
    assert lo - rng < sig["stop_loss"] < hi + rng  # derived from the data, not invented


def test_uptrend_produces_long_bias():
    r, cs = run(0.3)
    assert r["scores"]["long"] > r["scores"]["short"]
    assert r["multi_timeframe"]["trend"] in ("bullish", "strong_bullish")
    for s in r["signals"]:
        check_signal_invariants(s, cs)
        assert s["direction"] == "LONG"


def test_downtrend_produces_short_bias():
    r, cs = run(-0.3)
    assert r["scores"]["short"] > r["scores"]["long"]
    for s in r["signals"]:
        check_signal_invariants(s, cs)
        assert s["direction"] == "SHORT"


def test_random_walk_either_no_trade_or_valid():
    for seed in range(5):
        r, cs = run(0.0, seed)
        assert r["signals"] or r["no_trade"]["status"] == "NO_TRADE"
        for s in r["signals"]:
            check_signal_invariants(s, cs)


def test_score_is_not_a_probability_and_bounded():
    r, _ = run(0.3)
    sc = r["scores"]
    assert 0 <= sc["long"] <= 100 and 0 <= sc["short"] <= 100
    assert "PAS une probabilité" in sc["disclaimer"]
    assert set(sc["missing_components"]) >= {"order_flow", "open_interest"}  # absent inputs are declared


def test_insufficient_data_declared():
    cs = {"15m": make_candles("15m", 30)}
    r = engine.run("SOL-USDT-PERP", "binance", cs)
    assert r["timeframes"]["15m"]["available"] is False and r["signals"] == []


def test_book_metrics_and_walls():
    book = OrderBook("binance", "SOLUSDT", [(100.0 - i * 0.01, 10.0) for i in range(100)] + [(99.6, 500.0)],
                     [(100.01 + i * 0.01, 10.0) for i in range(100)], 1)
    m = book_metrics(book)
    assert m["spread_bps"] > 0 and m["depth"]["0.5%"]["imbalance"] > 0
    assert m["walls"][0]["side"] == "bid" and m["walls"][0]["price"] == 99.6
    wt = WallTracker()
    wt.update(m)
    book2 = OrderBook("binance", "SOLUSDT", book.bids[:-1], book.asks, 2)
    dyn = wt.update(book_metrics(book2))
    assert dyn["pulled_count"]["bid"] == 1


def test_trade_flow_and_liquidations():
    f = TradeFlow("binance", "SOLUSDT")
    now = 10_000_000
    for i in range(100):
        f.add_trade(Trade(now - 60_000 + i * 100, 100.0, 1.0, "sell"))
    f.add_liquidation(Liquidation("binance", "SOLUSDT", now - 1000, "long", 99.0, 10))
    snap = f.snapshot(atr=1.0, now_ms=now)
    assert snap["5m"]["delta"] == -100 and snap["absorption"]["type"] == "sell_absorption"
    assert snap["liquidations"]["5m"]["long_usd"] == 990.0


def test_absorption_none_without_atr():
    assert absorption({"buy_volume": 1, "sell_volume": 9, "delta": -8, "price_change": 0}, None) is None
