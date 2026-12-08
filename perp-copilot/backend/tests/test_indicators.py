import numpy as np

from app.analysis import indicators as ind
from app.analysis import volume as vol


def test_ema_matches_reference():
    x = np.arange(1, 21, dtype=float)
    e = ind.ema(x, 5)
    assert np.isnan(e[3]) and e[4] == 3.0  # seeded with SMA of first 5
    alpha = 2 / 6
    assert abs(e[5] - (alpha * 6 + (1 - alpha) * 3.0)) < 1e-12


def test_rsi_extremes():
    up = np.arange(1, 50, dtype=float)
    assert ind.last(ind.rsi(up)) == 100.0
    flat = np.ones(50)
    assert ind.last(ind.rsi(flat)) == 50.0
    down = up[::-1]
    assert ind.last(ind.rsi(down)) < 1


def test_atr_constant_range():
    h = np.full(30, 11.0); l = np.full(30, 9.0); c = np.full(30, 10.0)
    assert abs(ind.last(ind.atr(h, l, c)) - 2.0) < 1e-9


def test_macd_sign_in_trend():
    x = np.linspace(100, 200, 120)
    line, sig, hist = ind.macd(x)
    assert ind.last(line) > 0


def test_bollinger_contains_price():
    x = np.random.default_rng(0).normal(100, 1, 100)
    u, m, l, w = ind.bollinger(x)
    assert ind.last(l) < ind.last(m) < ind.last(u)


def test_vwap_resets_each_day():
    t = np.array([0, 3_600_000, 86_400_000, 90_000_000], dtype=np.int64)
    h = l = c = np.array([10.0, 20.0, 30.0, 40.0])
    v = np.ones(4)
    w = ind.vwap_session(t, h, l, c, v)
    assert w[1] == 15.0 and w[2] == 30.0 and w[3] == 35.0


def test_delta_and_cvd():
    v = np.array([10.0, 10.0]); tb = np.array([8.0, 2.0])
    d = vol.candle_delta(v, tb)
    assert list(d) == [6.0, -6.0] and list(vol.cvd(d)) == [6.0, 0.0]


def test_volume_profile_poc():
    h = np.array([101.0, 101.0, 110.0]); l = np.array([100.0, 100.0, 109.0]); v = np.array([1000.0, 1000.0, 10.0])
    vp = vol.volume_profile(h, l, v, bins=20)
    assert 100 <= vp["poc"] <= 101.5 and vp["val"] <= vp["poc"] <= vp["vah"]
