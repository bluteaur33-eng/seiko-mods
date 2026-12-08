"""Market structure: swings, HH/HL/LH/LL, BOS / CHoCH, FVG, order blocks, S/R, sweeps, Fibonacci."""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np


@dataclass
class Swing:
    idx: int
    price: float
    kind: str  # "high" | "low"
    label: str = ""  # HH / LH / HL / LL


@dataclass
class StructureEvent:
    idx: int
    kind: str  # BOS | CHoCH
    direction: str  # bullish | bearish
    level: float


def find_swings(high: np.ndarray, low: np.ndarray, left: int = 3, right: int = 3) -> list[Swing]:
    swings: list[Swing] = []
    n = len(high)
    for i in range(left, n - right):
        wh = high[i - left : i + right + 1]
        wl = low[i - left : i + right + 1]
        if high[i] == wh.max() and (wh == high[i]).sum() == 1:
            swings.append(Swing(i, float(high[i]), "high"))
        if low[i] == wl.min() and (wl == low[i]).sum() == 1:
            swings.append(Swing(i, float(low[i]), "low"))
    swings.sort(key=lambda s: s.idx)
    last_h = last_l = None
    for s in swings:
        if s.kind == "high":
            s.label = "" if last_h is None else ("HH" if s.price > last_h else "LH")
            last_h = s.price
        else:
            s.label = "" if last_l is None else ("HL" if s.price > last_l else "LL")
            last_l = s.price
    return swings


def structure_bias(swings: list[Swing]) -> tuple[str, float]:
    """Bias from the last two swing highs and lows. Returns (label, value in [-1, 1])."""
    highs = [s for s in swings if s.kind == "high" and s.label][-2:]
    lows = [s for s in swings if s.kind == "low" and s.label][-2:]
    pts = sum(1 if s.label == "HH" else -1 for s in highs) + sum(1 if s.label == "HL" else -1 for s in lows)
    total = len(highs) + len(lows)
    if total == 0:
        return "undefined", 0.0
    v = pts / total
    label = "bullish" if v >= 0.5 else "bearish" if v <= -0.5 else "mixed"
    return label, v


def structure_events(close: np.ndarray, swings: list[Swing], right: int = 3) -> list[StructureEvent]:
    """BOS = close beyond the last swing in the trend direction; CHoCH = first break against it.

    A swing is only usable once it is confirmed (`right` bars after it).
    """
    events: list[StructureEvent] = []
    trend = 0
    last_high: Swing | None = None
    last_low: Swing | None = None
    si = 0
    broken_high = broken_low = -1
    for i in range(len(close)):
        while si < len(swings) and swings[si].idx + right <= i:
            s = swings[si]
            if s.kind == "high":
                last_high = s
            else:
                last_low = s
            si += 1
        if last_high and close[i] > last_high.price and broken_high != last_high.idx:
            kind = "CHoCH" if trend == -1 else "BOS"
            events.append(StructureEvent(i, kind, "bullish", last_high.price))
            trend, broken_high = 1, last_high.idx
        elif last_low and close[i] < last_low.price and broken_low != last_low.idx:
            kind = "CHoCH" if trend == 1 else "BOS"
            events.append(StructureEvent(i, kind, "bearish", last_low.price))
            trend, broken_low = -1, last_low.idx
    return events


def fair_value_gaps(high: np.ndarray, low: np.ndarray, close: np.ndarray, lookback: int = 100) -> list[dict]:
    """Unfilled 3-candle imbalances in the last `lookback` bars."""
    out = []
    n = len(close)
    for i in range(max(2, n - lookback), n):
        if low[i] > high[i - 2]:
            top, bottom, d = float(low[i]), float(high[i - 2]), "bullish"
            filled = bool((low[i + 1 :] <= bottom).any()) if i + 1 < n else False
        elif high[i] < low[i - 2]:
            top, bottom, d = float(low[i - 2]), float(high[i]), "bearish"
            filled = bool((high[i + 1 :] >= top).any()) if i + 1 < n else False
        else:
            continue
        if not filled:
            out.append({"idx": i - 1, "direction": d, "top": top, "bottom": bottom})
    return out


def order_blocks(
    open_: np.ndarray, high: np.ndarray, low: np.ndarray, close: np.ndarray, events: list[StructureEvent], lookback: int = 10
) -> list[dict]:
    """Last opposite-colour candle before the impulse that produced a BOS/CHoCH, if not mitigated since."""
    out = []
    n = len(close)
    for ev in events[-8:]:
        rng = range(ev.idx - 1, max(ev.idx - lookback, 0) - 1, -1)
        for j in rng:
            bearish_candle = close[j] < open_[j]
            if (ev.direction == "bullish" and bearish_candle) or (ev.direction == "bearish" and not bearish_candle):
                top, bottom = float(high[j]), float(low[j])
                after = slice(ev.idx + 1, n)
                mitigated = (
                    bool((low[after] < bottom).any()) if ev.direction == "bullish" else bool((high[after] > top).any())
                )
                if not mitigated:
                    out.append({"idx": j, "direction": ev.direction, "top": top, "bottom": bottom, "from": ev.kind})
                break
    return out


def support_resistance(swings: list[Swing], price: float, atr_value: float, max_levels: int = 4) -> dict:
    """Cluster swing prices within 0.5 ATR; strength = number of touches."""
    if not swings or not np.isfinite(atr_value) or atr_value <= 0:
        return {"supports": [], "resistances": []}
    tol = 0.5 * atr_value
    clusters: list[dict] = []
    for s in sorted(swings, key=lambda s: s.price):
        if clusters and s.price - clusters[-1]["prices"][-1] <= tol:
            clusters[-1]["prices"].append(s.price)
            clusters[-1]["last_idx"] = max(clusters[-1]["last_idx"], s.idx)
        else:
            clusters.append({"prices": [s.price], "last_idx": s.idx})
    levels = [{"price": float(np.mean(c["prices"])), "touches": len(c["prices"]), "last_idx": c["last_idx"]} for c in clusters]
    supports = sorted([lv for lv in levels if lv["price"] < price], key=lambda lv: -lv["price"])[:max_levels]
    resistances = sorted([lv for lv in levels if lv["price"] > price], key=lambda lv: lv["price"])[:max_levels]
    return {"supports": supports, "resistances": resistances}


def liquidity_pools(swings: list[Swing], atr_value: float, price: float) -> list[dict]:
    """Equal highs / equal lows: where resting stop orders are LIKELY (structural estimate, not order data)."""
    out = []
    tol = 0.15 * atr_value if np.isfinite(atr_value) else 0
    for kind in ("high", "low"):
        pts = sorted([s for s in swings if s.kind == kind][-30:], key=lambda s: s.price)
        i = 0
        while i < len(pts):
            grp = [pts[i]]
            while i + 1 < len(pts) and pts[i + 1].price - grp[0].price <= tol:
                i += 1
                grp.append(pts[i])
            if len(grp) >= 2:
                lvl = float(np.mean([g.price for g in grp]))
                side = "buy-side (above highs)" if kind == "high" else "sell-side (below lows)"
                if (kind == "high" and lvl > price) or (kind == "low" and lvl < price):
                    out.append({"price": lvl, "touches": len(grp), "side": side, "estimated": True})
            i += 1
    return out


def detect_sweep(high: np.ndarray, low: np.ndarray, close: np.ndarray, swings: list[Swing], bars: int = 3) -> dict | None:
    """Wick beyond a prior confirmed swing then close back inside, within the last `bars` candles."""
    n = len(close)
    for i in range(n - 1, max(n - 1 - bars, 0), -1):
        prior = [s for s in swings if s.idx < i - 3]
        lows = [s for s in prior if s.kind == "low"][-3:]
        highs = [s for s in prior if s.kind == "high"][-3:]
        for s in lows:
            if low[i] < s.price and close[i] > s.price:
                return {"idx": i, "direction": "bullish", "swept_level": s.price, "extreme": float(low[i])}
        for s in highs:
            if high[i] > s.price and close[i] < s.price:
                return {"idx": i, "direction": "bearish", "swept_level": s.price, "extreme": float(high[i])}
    return None


def fibonacci(high: np.ndarray, low: np.ndarray, lookback: int = 120) -> dict:
    h = high[-lookback:]
    lo = low[-lookback:]
    hi_i, lo_i = int(np.argmax(h)), int(np.argmin(lo))
    hi, lw = float(h[hi_i]), float(lo[lo_i])
    up_leg = lo_i < hi_i  # low came first: retracements measured down from the high
    ratios = [0.236, 0.382, 0.5, 0.618, 0.786]
    levels = {str(r): (hi - (hi - lw) * r) if up_leg else (lw + (hi - lw) * r) for r in ratios}
    return {"swing_high": hi, "swing_low": lw, "leg": "up" if up_leg else "down", "levels": levels}


def swings_dict(swings: list[Swing], n: int = 8) -> list[dict]:
    return [asdict(s) for s in swings[-n:]]
