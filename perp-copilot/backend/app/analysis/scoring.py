"""LONG / SHORT scores on 100. This is a CONFLUENCE score, not a probability of success.

Each directional component yields v in [-1, 1] (+ = bullish). LONG collects the positive
parts, SHORT the negative parts, so an undecided market gives LOW scores on both sides.
"""
from __future__ import annotations

import math
from typing import Any

WEIGHTS = {
    "trend": 20,
    "structure": 10,
    "order_flow": 15,
    "volume": 10,
    "open_interest": 10,
    "funding": 5,
    "liquidity": 5,
    "market_context": 10,
    "news": 5,
}
QUALITY_WEIGHT = 10  # volatility suitability, applied to both sides


def _tanh(x: float) -> float:
    return math.tanh(x) if math.isfinite(x) else 0.0


def components(ctx: dict[str, Any]) -> dict[str, dict[str, Any]]:
    tfs, mtf = ctx["tfs"], ctx["mtf"]
    c: dict[str, dict[str, Any]] = {}

    def put(name: str, v: float | None, why: str) -> None:
        c[name] = {"value": None if v is None else round(max(-1, min(1, v)), 3), "weight": WEIGHTS[name], "why": why}

    put("trend", mtf.get("score", 0) / 100 if mtf.get("score") is not None else None,
        f"tendance multi-UT {mtf.get('trend')} ({mtf.get('alignment')})")

    svals, why = [], []
    for tf in ("15m", "1h"):
        a = tfs.get(tf, {})
        if a.get("available"):
            sv = a["components"]["structure"]["value"]
            evs = a["structure"]["last_events"]
            if evs:
                sv = 0.6 * sv + 0.4 * (1 if evs[-1]["direction"] == "bullish" else -1)
                why.append(f"{tf}: {evs[-1]['kind']} {evs[-1]['direction']}")
            svals.append(sv)
    put("structure", sum(svals) / len(svals) if svals else None, ", ".join(why) or "structure")

    book, flow = ctx.get("book") or {}, ctx.get("flow") or {}
    of_parts, of_why = [], []
    if book.get("available"):
        imb = book["depth"].get("0.5%", {}).get("imbalance", 0)
        of_parts.append((0.4, imb * 1.5))
        of_why.append(f"déséquilibre carnet ±0.5% {imb:+.2f}")
    if flow.get("15m"):
        w = flow["15m"]
        tot = w["buy_volume"] + w["sell_volume"]
        if tot > 0:
            r = w["delta"] / tot
            of_parts.append((0.6, r * 3))
            of_why.append(f"delta agressif 15m {r:+.2f}")
    ab = (flow.get("absorption") or {}).get("type")
    if ab:
        of_parts.append((0.3, 0.8 if ab == "sell_absorption" else -0.8))
        of_why.append(ab)
    if of_parts:
        wsum = sum(w for w, _ in of_parts)
        put("order_flow", sum(w * _tanh(x) for w, x in of_parts) / wsum, ", ".join(of_why))
    else:
        put("order_flow", None, "flux non disponible")

    vparts, vwhy = [], []
    for tf in ("15m", "1h"):
        d = tfs.get(tf, {}).get("delta", {})
        if d.get("available"):
            vparts.append(_tanh((d.get("cvd_slope_20") or 0) / 2))
            vwhy.append(f"pente CVD {tf} {d.get('cvd_slope_20')}")
            if d.get("cvd_divergence"):
                vparts.append(0.6 if d["cvd_divergence"] == "bullish" else -0.6)
                vwhy.append(f"divergence CVD {d['cvd_divergence']} ({tf})")
    a15 = tfs.get("15m", {})
    if a15.get("available") and (a15["indicators"].get("relative_volume") or 0) >= 1.5:
        ch = a15["chart"]
        up = ch["c"][-2] >= ch["o"][-2]
        vparts.append(0.5 if up else -0.5)
        vwhy.append(f"volume relatif 15m x{a15['indicators']['relative_volume']}")
    put("volume", sum(vparts) / len(vparts) if vparts else None, ", ".join(vwhy) or "volume")

    oi = (ctx.get("derivs") or {}).get("oi") or {}
    q = oi.get("quadrant")
    put("open_interest", q.get("bias") if q else None, q["label"] if q else "OI indisponible")

    fund = (ctx.get("derivs") or {}).get("funding") or {}
    crowd = fund.get("crowding")
    fv = {"longs_crowded": -0.7, "shorts_crowded": 0.7}.get(crowd, 0.0) if fund.get("by_venue") else None
    put("funding", fv, f"funding (lecture contrariante): {crowd or 'neutre'}")

    lparts, lwhy = [], []
    for tf in ("15m", "1h"):
        sw = tfs.get(tf, {}).get("structure", {}).get("sweep") if tfs.get(tf, {}).get("available") else None
        if sw:
            lparts.append(0.8 if sw["direction"] == "bullish" else -0.8)
            lwhy.append(f"sweep {sw['direction']} {tf} @ {sw['swept_level']:.4g}")
    put("liquidity", sum(lparts) / len(lparts) if lparts else 0.0, ", ".join(lwhy) or "pas de sweep récent")

    mc = ctx.get("market_context") or {}
    if mc:
        vals = [v / 100 for v in mc.values() if v is not None]
        put("market_context", sum(vals) / len(vals) if vals else None, ", ".join(f"{k} {v:+.0f}" for k, v in mc.items() if v is not None))
    else:
        put("market_context", None, "contexte BTC/ETH indisponible")

    nb = ctx.get("news_bias")
    put("news", nb.get("value") if nb else None, nb.get("why", "") if nb else "pas d'actualité pertinente")
    return c


def volatility_quality(tfs: dict[str, dict]) -> tuple[float, str]:
    a = tfs.get("1h") if tfs.get("1h", {}).get("available") else tfs.get("15m", {})
    p = (a or {}).get("indicators", {}).get("atr_percentile")
    if p is None:
        return 0.5, "volatilité inconnue"
    if p >= 92:
        return 0.3, f"volatilité extrême (percentile ATR {p:.0f})"
    if p <= 8:
        return 0.5, f"volatilité très faible (percentile ATR {p:.0f})"
    return 1.0, f"volatilité exploitable (percentile ATR {p:.0f})"


def score(ctx: dict[str, Any]) -> dict[str, Any]:
    comps = components(ctx)
    avail = {k: v for k, v in comps.items() if v["value"] is not None}
    wsum = sum(v["weight"] for v in avail.values()) or 1
    dir_max = 100 - QUALITY_WEIGHT
    long_dir = sum(v["weight"] * max(0, v["value"]) for v in avail.values()) / wsum * dir_max
    short_dir = sum(v["weight"] * max(0, -v["value"]) for v in avail.values()) / wsum * dir_max
    q, qwhy = volatility_quality(ctx["tfs"])
    long_s = long_dir + QUALITY_WEIGHT * q * (long_dir / dir_max)
    short_s = short_dir + QUALITY_WEIGHT * q * (short_dir / dir_max)
    missing = [k for k, v in comps.items() if v["value"] is None]
    return {
        "long": round(long_s, 1),
        "short": round(short_s, 1),
        "components": comps,
        "volatility_quality": {"value": q, "why": qwhy, "weight": QUALITY_WEIGHT},
        "missing_components": missing,
        "coverage_pct": round(wsum / sum(WEIGHTS.values()) * 100, 1),
        "disclaimer": "Score de confluence /100. Ce n'est PAS une probabilité de réussite.",
    }
