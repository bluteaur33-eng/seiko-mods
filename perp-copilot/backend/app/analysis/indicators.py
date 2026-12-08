"""Technical indicators on numpy arrays. NaN where not enough history."""
from __future__ import annotations

import numpy as np

Arr = np.ndarray


def ema(x: Arr, period: int) -> Arr:
    out = np.full(len(x), np.nan)
    if len(x) < period:
        return out
    alpha = 2.0 / (period + 1)
    out[period - 1] = np.mean(x[:period])
    for i in range(period, len(x)):
        out[i] = alpha * x[i] + (1 - alpha) * out[i - 1]
    return out


def sma(x: Arr, period: int) -> Arr:
    out = np.full(len(x), np.nan)
    if len(x) < period:
        return out
    c = np.cumsum(np.insert(x.astype(float), 0, 0.0))
    out[period - 1 :] = (c[period:] - c[:-period]) / period
    return out


def _wilder(x: Arr, period: int) -> Arr:
    out = np.full(len(x), np.nan)
    if len(x) < period:
        return out
    out[period - 1] = np.mean(x[:period])
    for i in range(period, len(x)):
        out[i] = (out[i - 1] * (period - 1) + x[i]) / period
    return out


def rsi(close: Arr, period: int = 14) -> Arr:
    out = np.full(len(close), np.nan)
    if len(close) <= period:
        return out
    d = np.diff(close)
    gain = np.where(d > 0, d, 0.0)
    loss = np.where(d < 0, -d, 0.0)
    ag, al = _wilder(gain, period), _wilder(loss, period)
    with np.errstate(divide="ignore", invalid="ignore"):
        rs = ag / al
        r = 100 - 100 / (1 + rs)
    r = np.where((al == 0) & (ag > 0), 100.0, r)
    r = np.where((al == 0) & (ag == 0), 50.0, r)
    out[1:] = r
    return out


def macd(close: Arr, fast: int = 12, slow: int = 26, signal: int = 9) -> tuple[Arr, Arr, Arr]:
    line = ema(close, fast) - ema(close, slow)
    sig = np.full(len(close), np.nan)
    valid = ~np.isnan(line)
    if valid.sum() >= signal:
        idx = np.where(valid)[0]
        sig[idx] = ema(line[idx], signal)
    return line, sig, line - sig


def true_range(high: Arr, low: Arr, close: Arr) -> Arr:
    prev = np.roll(close, 1)
    prev[0] = close[0]
    return np.maximum(high - low, np.maximum(np.abs(high - prev), np.abs(low - prev)))


def atr(high: Arr, low: Arr, close: Arr, period: int = 14) -> Arr:
    return _wilder(true_range(high, low, close), period)


def bollinger(close: Arr, period: int = 20, k: float = 2.0) -> tuple[Arr, Arr, Arr, Arr]:
    mid = sma(close, period)
    std = np.full(len(close), np.nan)
    for i in range(period - 1, len(close)):
        std[i] = np.std(close[i - period + 1 : i + 1])
    upper, lower = mid + k * std, mid - k * std
    with np.errstate(divide="ignore", invalid="ignore"):
        width = (upper - lower) / mid
    return upper, mid, lower, width


def adx(high: Arr, low: Arr, close: Arr, period: int = 14) -> Arr:
    up = np.diff(high, prepend=high[0])
    dn = -np.diff(low, prepend=low[0])
    plus_dm = np.where((up > dn) & (up > 0), up, 0.0)
    minus_dm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = _wilder(true_range(high, low, close), period)
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi = 100 * _wilder(plus_dm, period) / tr
        mdi = 100 * _wilder(minus_dm, period) / tr
        dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    out = np.full(len(close), np.nan)
    valid = np.where(~np.isnan(dx))[0]
    if len(valid) >= period:
        out[valid] = _wilder(np.nan_to_num(dx[valid]), period)
    return out


def vwap_session(time_ms: Arr, high: Arr, low: Arr, close: Arr, volume: Arr) -> Arr:
    """VWAP anchored at each UTC day start (typical price weighted)."""
    tp = (high + low + close) / 3
    day = (time_ms // 86_400_000).astype(np.int64)
    out = np.full(len(close), np.nan)
    pv = vv = 0.0
    cur = None
    for i in range(len(close)):
        if day[i] != cur:
            cur, pv, vv = day[i], 0.0, 0.0
        pv += tp[i] * volume[i]
        vv += volume[i]
        out[i] = pv / vv if vv > 0 else tp[i]
    return out


def percentile_rank(x: Arr, lookback: int = 200) -> float:
    """Rank (0-100) of the last finite value vs the last `lookback` finite values."""
    v = x[~np.isnan(x)][-lookback:]
    if len(v) < 20:
        return float("nan")
    return float((v[:-1] < v[-1]).mean() * 100)


def last(x: Arr) -> float:
    v = x[~np.isnan(x)]
    return float(v[-1]) if len(v) else float("nan")
