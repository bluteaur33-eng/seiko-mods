"""Volume analysis: delta / CVD from taker-buy volume, relative volume, volume profile."""
from __future__ import annotations

import numpy as np


def candle_delta(volume: np.ndarray, taker_buy: np.ndarray) -> np.ndarray:
    """Delta = aggressive buys - aggressive sells = 2*taker_buy - volume."""
    return 2 * taker_buy - volume


def cvd(delta: np.ndarray) -> np.ndarray:
    return np.cumsum(delta)


def relative_volume(volume: np.ndarray, period: int = 20) -> float:
    if len(volume) < period + 1:
        return float("nan")
    base = np.mean(volume[-period - 1 : -1])
    return float(volume[-1] / base) if base > 0 else float("nan")


def slope(x: np.ndarray, n: int) -> float:
    """Least-squares slope of the last n points, normalised by mean |x| scale (unitless)."""
    y = x[-n:]
    if len(y) < 3:
        return 0.0
    t = np.arange(len(y))
    s = np.polyfit(t, y, 1)[0]
    scale = np.mean(np.abs(np.diff(y))) or 1.0
    return float(s / scale)


def cvd_divergence(close: np.ndarray, cvd_: np.ndarray, n: int = 20) -> str | None:
    """Price makes a new n-bar high while CVD does not (bearish), or the mirror (bullish)."""
    if len(close) < n + 1:
        return None
    pc, cc = close[-n:], cvd_[-n:]
    if close[-1] >= pc.max() and cvd_[-1] < cc.max() - 0.25 * (cc.max() - cc.min()):
        return "bearish"
    if close[-1] <= pc.min() and cvd_[-1] > cc.min() + 0.25 * (cc.max() - cc.min()):
        return "bullish"
    return None


def volume_profile(high: np.ndarray, low: np.ndarray, volume: np.ndarray, bins: int = 48, value_area: float = 0.70) -> dict:
    """Distribute each candle's volume uniformly across its range. Returns POC / VAH / VAL."""
    lo, hi = float(np.min(low)), float(np.max(high))
    if hi <= lo:
        return {}
    edges = np.linspace(lo, hi, bins + 1)
    hist = np.zeros(bins)
    for h, l, v in zip(high, low, volume):
        if v <= 0:
            continue
        a = np.searchsorted(edges, l, side="right") - 1
        b = np.searchsorted(edges, h, side="left")
        a, b = max(a, 0), min(max(b, a + 1), bins)
        hist[a:b] += v / (b - a)
    poc_i = int(np.argmax(hist))
    total, acc = hist.sum(), hist[poc_i]
    lo_i = hi_i = poc_i
    while acc < value_area * total and (lo_i > 0 or hi_i < bins - 1):
        down = hist[lo_i - 1] if lo_i > 0 else -1
        up = hist[hi_i + 1] if hi_i < bins - 1 else -1
        if up >= down:
            hi_i += 1
            acc += hist[hi_i]
        else:
            lo_i -= 1
            acc += hist[lo_i]
    centers = (edges[:-1] + edges[1:]) / 2
    return {
        "poc": float(centers[poc_i]),
        "vah": float(edges[hi_i + 1]),
        "val": float(edges[lo_i]),
        "bins": [{"price": float(p), "volume": float(v)} for p, v in zip(centers, hist)],
    }
