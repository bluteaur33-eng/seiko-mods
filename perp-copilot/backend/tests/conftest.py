import os
import time

import numpy as np
import pytest

os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret-0123456789")
os.environ.setdefault("ENV", "test")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")

from app.connectors.base import Candles  # noqa: E402


def make_candles(tf="15m", n=400, drift=0.0, vol=0.6, seed=1, start=150.0, sec=900, taker=True, buy_bias=0.1):
    """Synthetic OHLCV used only by tests (never by the application)."""
    rng = np.random.default_rng(seed)
    t0 = int(time.time() * 1000) - n * sec * 1000
    p = start + np.cumsum(rng.normal(drift, vol, n))
    c = Candles("binance", "SOLUSDT", tf, taker_buy=[] if taker else None)
    for i in range(n):
        o = p[i - 1] if i else p[0]
        cl = p[i]
        h = max(o, cl) + abs(rng.normal(0, vol / 2))
        lo = min(o, cl) - abs(rng.normal(0, vol / 2))
        v = abs(rng.normal(1000, 300)) + 1
        c.time.append(t0 + i * sec * 1000)
        c.open.append(float(o)); c.high.append(float(h)); c.low.append(float(lo)); c.close.append(float(cl)); c.volume.append(float(v))
        if taker:
            c.taker_buy.append(float(v * (0.5 + buy_bias * np.sign(cl - o))))
    return c


@pytest.fixture
def candles_factory():
    return make_candles
