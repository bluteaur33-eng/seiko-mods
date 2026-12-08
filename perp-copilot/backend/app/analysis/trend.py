"""Per-timeframe technical read and multi-timeframe alignment."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from app.analysis import indicators as ind
from app.analysis import structure as st
from app.analysis import volume as vol
from app.connectors.base import Candles

INTRADAY = {"1m", "5m", "15m", "1h"}


def _f(x: float, nd: int = 6) -> float | None:
    return None if x is None or not math.isfinite(x) else round(float(x), nd)


def trend_label(score: float) -> str:
    if score >= 60:
        return "strong_bullish"
    if score >= 25:
        return "bullish"
    if score <= -60:
        return "strong_bearish"
    if score <= -25:
        return "bearish"
    return "neutral"


def analyze_timeframe(c: Candles) -> dict[str, Any]:
    """Full technical read of one timeframe. Requires >= 60 candles; uses only closed candles."""
    if len(c) < 60:
        return {"timeframe": c.timeframe, "available": False, "reason": f"only {len(c)} candles"}
    # drop the still-forming last candle for indicators that need closed bars
    o, h, l, cl, v = (np.asarray(a[:-1], dtype=float) for a in (c.open, c.high, c.low, c.close, c.volume))
    t = np.asarray(c.time[:-1], dtype=np.int64)
    price = float(c.close[-1])

    e9, e21, e50, e200 = ind.ema(cl, 9), ind.ema(cl, 21), ind.ema(cl, 50), ind.ema(cl, 200)
    r = ind.rsi(cl)
    m_line, m_sig, m_hist = ind.macd(cl)
    a = ind.atr(h, l, cl)
    bb_u, bb_m, bb_l, bb_w = ind.bollinger(cl)
    adx_ = ind.adx(h, l, cl)
    vwap = ind.vwap_session(t, h, l, cl, v)
    atr_v = ind.last(a)

    swings = st.find_swings(h, l)
    events = st.structure_events(cl, swings)
    s_label, s_val = st.structure_bias(swings)

    comps: dict[str, tuple[float, float, str]] = {}  # name -> (value[-1,1], weight, explanation)
    l9, l21, l50, l200 = ind.last(e9), ind.last(e21), ind.last(e50), ind.last(e200)
    if l9 > l21 > l50:
        comps["ema_stack"] = (1.0 if price > l21 else 0.5, 0.25, "EMA 9 > 21 > 50")
    elif l9 < l21 < l50:
        comps["ema_stack"] = (-1.0 if price < l21 else -0.5, 0.25, "EMA 9 < 21 < 50")
    else:
        comps["ema_stack"] = (0.0, 0.25, "EMA 9/21/50 entremêlées")
    if math.isfinite(l200):
        comps["ema200"] = (1.0 if price > l200 else -1.0, 0.15, f"prix {'au-dessus' if price > l200 else 'sous'} EMA200")
    if math.isfinite(atr_v) and atr_v > 0 and np.isfinite(e50[-10]):
        sl = math.tanh((l50 - e50[-10]) / atr_v)
        comps["ema50_slope"] = (sl, 0.15, f"pente EMA50 {'positive' if sl > 0 else 'négative'}")
    comps["structure"] = (s_val, 0.20, f"structure {s_label}")
    mh = ind.last(m_hist)
    if math.isfinite(mh):
        comps["macd"] = (1.0 if mh > 0 else -1.0, 0.10, f"histogramme MACD {'>' if mh > 0 else '<'} 0")
    rl = ind.last(r)
    if math.isfinite(rl):
        comps["rsi"] = (float(np.clip((rl - 50) / 25, -1, 1)), 0.10, f"RSI {rl:.1f}")
    if c.timeframe in INTRADAY:
        lv = ind.last(vwap)
        comps["vwap"] = (1.0 if price > lv else -1.0, 0.05, f"prix {'>' if price > lv else '<'} VWAP")
    wsum = sum(w for _, w, _ in comps.values())
    score = 100 * sum(val * w for val, w, _ in comps.values()) / wsum

    # --- volume / delta ------------------------------------------------------
    delta_info: dict[str, Any] = {"available": False}
    cvd_arr = None
    if c.taker_buy is not None:
        tb = np.asarray(c.taker_buy[:-1], dtype=float)
        d = vol.candle_delta(v, tb)
        cvd_arr = vol.cvd(d[-200:])
        delta_info = {
            "available": True,
            "source": f"{c.venue} perp taker-buy volume (klines)",
            "last_delta": _f(d[-1]),
            "delta_20": _f(d[-20:].sum()),
            "buy_volume_20": _f(tb[-20:].sum()),
            "sell_volume_20": _f((v[-20:] - tb[-20:]).sum()),
            "cvd_slope_20": _f(vol.slope(cvd_arr, 20), 3),
            "cvd_divergence": vol.cvd_divergence(cl[-200:], cvd_arr),
            "cvd_series": [_f(x, 2) for x in cvd_arr[-100:]],
        }

    # --- regime-ish phase tags -------------------------------------------------
    adx_l = ind.last(adx_)
    bbw_pct = ind.percentile_rank(bb_w)
    atr_pct = ind.percentile_rank(a / cl)
    rng_hi, rng_lo = float(h[-20:].max()), float(l[-20:].min())
    phases: list[str] = []
    consolidating = math.isfinite(adx_l) and adx_l < 20 and (not math.isfinite(bbw_pct) or bbw_pct < 50)
    if consolidating:
        phases.append("consolidation")
    if math.isfinite(atr_pct):
        if atr_pct >= 80:
            phases.append("high_volatility")
        elif atr_pct <= 20:
            phases.append("low_volatility")
    if math.isfinite(atr_v):
        squeeze = math.isfinite(bbw_pct) and bbw_pct <= 25
        if (consolidating or squeeze) and rng_hi - price <= 0.3 * atr_v:
            phases.append("potential_breakout")
        if (consolidating or squeeze) and price - rng_lo <= 0.3 * atr_v:
            phases.append("potential_breakdown")
    recent_choch = [e for e in events if e.kind == "CHoCH" and e.idx >= len(cl) - 6]
    if recent_choch or (delta_info.get("cvd_divergence")):
        phases.append("potential_reversal")
    if consolidating and delta_info.get("available"):
        sl = delta_info["cvd_slope_20"] or 0
        if sl > 0.3:
            phases.append("accumulation_hypothesis")
        elif sl < -0.3:
            phases.append("distribution_hypothesis")
    if score >= 25:
        phases.insert(0, "uptrend")
    elif score <= -25:
        phases.insert(0, "downtrend")

    sr = st.support_resistance(swings, price, atr_v)
    vp = vol.volume_profile(h[-200:], l[-200:], v[-200:])
    return {
        "timeframe": c.timeframe,
        "available": True,
        "venue": c.venue,
        "price": price,
        "trend_score": round(score, 1),
        "trend": trend_label(score),
        "components": {k: {"value": round(val, 3), "weight": w, "why": why} for k, (val, w, why) in comps.items()},
        "phases": phases,
        "indicators": {
            "ema9": _f(l9), "ema21": _f(l21), "ema50": _f(l50), "ema200": _f(l200),
            "rsi": _f(rl, 2), "macd": _f(ind.last(m_line)), "macd_signal": _f(ind.last(m_sig)), "macd_hist": _f(mh),
            "atr": _f(atr_v), "atr_pct": _f(atr_v / price * 100 if price else float("nan"), 3),
            "atr_percentile": _f(atr_pct, 1), "bb_upper": _f(ind.last(bb_u)), "bb_mid": _f(ind.last(bb_m)),
            "bb_lower": _f(ind.last(bb_l)), "bb_width_percentile": _f(bbw_pct, 1), "adx": _f(adx_l, 1),
            "vwap": _f(ind.last(vwap)) if c.timeframe in INTRADAY else None,
            "relative_volume": _f(vol.relative_volume(v), 2),
        },
        "structure": {
            "bias": s_label,
            "swings": st.swings_dict(swings),
            "last_events": [e.__dict__ for e in events[-4:]],
            "fvg": st.fair_value_gaps(h, l, cl)[-4:],
            "order_blocks": st.order_blocks(o, h, l, cl, events)[-3:],
            "supports": sr["supports"],
            "resistances": sr["resistances"],
            "liquidity_pools": st.liquidity_pools(swings, atr_v, price),
            "sweep": st.detect_sweep(h, l, cl, swings),
            "range_20": {"high": rng_hi, "low": rng_lo},
            "fibonacci": st.fibonacci(h, l),
        },
        "volume_profile": {k: vp.get(k) for k in ("poc", "vah", "val")} if vp else {},
        "delta": delta_info,
        "chart": {
            "t": [int(x) for x in c.time[-120:]],
            "o": c.open[-120:], "h": c.high[-120:], "l": c.low[-120:], "c": c.close[-120:], "v": c.volume[-120:],
        },
    }


def multi_timeframe(tfs: dict[str, dict]) -> dict[str, Any]:
    avail = {k: v for k, v in tfs.items() if v.get("available")}
    if not avail:
        return {"alignment": "unknown", "summary": "données insuffisantes"}
    weights = {"1m": 0.5, "5m": 0.75, "15m": 1.0, "1h": 1.5, "4h": 2.0, "1d": 2.0}
    wsum = sum(weights.get(k, 1) for k in avail)
    agg = sum(v["trend_score"] * weights.get(k, 1) for k, v in avail.items()) / wsum
    signs = {k: (1 if v["trend_score"] >= 25 else -1 if v["trend_score"] <= -25 else 0) for k, v in avail.items()}
    bull = [k for k, s in signs.items() if s > 0]
    bear = [k for k, s in signs.items() if s < 0]
    if bull and not bear and len(bull) >= len(avail) - 1:
        alignment = "aligned_bullish"
    elif bear and not bull and len(bear) >= len(avail) - 1:
        alignment = "aligned_bearish"
    elif bull and bear:
        alignment = "conflicting"
    else:
        alignment = "mixed"
    htf = [k for k in ("4h", "1d") if k in avail]
    ltf = [k for k in ("5m", "15m") if k in avail]
    return {
        "score": round(agg, 1),
        "trend": trend_label(agg),
        "alignment": alignment,
        "bullish_tfs": bull,
        "bearish_tfs": bear,
        "htf_trend": trend_label(np.mean([avail[k]["trend_score"] for k in htf])) if htf else None,
        "ltf_trend": trend_label(np.mean([avail[k]["trend_score"] for k in ltf])) if ltf else None,
    }
