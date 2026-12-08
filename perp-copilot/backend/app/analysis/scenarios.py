"""Bullish / bearish / neutral scenarios built from real key levels."""
from __future__ import annotations

from typing import Any


def _fmt(x: float | None) -> str:
    return "n/d" if x is None else f"{x:.6g}"


def build(ctx: dict[str, Any], scores: dict[str, Any]) -> dict[str, Any]:
    a = ctx["tfs"].get("1h") if ctx["tfs"].get("1h", {}).get("available") else ctx["tfs"].get("15m", {})
    if not a or not a.get("available"):
        return {"available": False}
    price, atr = a["price"], a["indicators"]["atr"] or 0
    st = a["structure"]
    res = [lv["price"] for lv in st["resistances"]] or [st["range_20"]["high"]]
    sup = [lv["price"] for lv in st["supports"]] or [st["range_20"]["low"]]
    r1, s1 = res[0], sup[0]
    r2 = res[1] if len(res) > 1 else r1 + 1.5 * atr
    s2 = sup[1] if len(sup) > 1 else s1 - 1.5 * atr
    comps = scores["components"]
    bull = [f"{k}: {v['why']}" for k, v in comps.items() if (v["value"] or 0) > 0.15]
    bear = [f"{k}: {v['why']}" for k, v in comps.items() if (v["value"] or 0) < -0.15]
    tf = a["timeframe"]
    return {
        "available": True,
        "timeframe": tf,
        "price": price,
        "bullish": {
            "trigger": f"clôture {tf} au-dessus de {_fmt(r1)} (résistance)",
            "confirmation": "retest tenu de l'ancienne résistance, delta/CVD positifs, OI en hausse sans funding excessif",
            "zone": [round(r1 - 0.25 * atr, 8), round(r1 + 0.25 * atr, 8)],
            "targets": [round(r2, 8), round(r2 + atr, 8)],
            "invalidation": f"retour sous {_fmt(r1 - 0.5 * atr)} après la cassure",
            "supporting": bull,
            "contradicting": bear,
        },
        "bearish": {
            "trigger": f"clôture {tf} sous {_fmt(s1)} (support)",
            "confirmation": "retest raté du support cassé, delta/CVD négatifs, OI en hausse (nouveaux shorts) ou liquidations de longs",
            "zone": [round(s1 - 0.25 * atr, 8), round(s1 + 0.25 * atr, 8)],
            "targets": [round(s2, 8), round(s2 - atr, 8)],
            "invalidation": f"retour au-dessus de {_fmt(s1 + 0.5 * atr)} après la cassure",
            "supporting": bear,
            "contradicting": bull,
        },
        "neutral": {
            "trigger": f"le prix reste entre {_fmt(s1)} et {_fmt(r1)}",
            "confirmation": "ADX bas, bandes de Bollinger qui se resserrent, delta équilibré, OI stable",
            "zone": [round(s1, 8), round(r1, 8)],
            "targets": [round((s1 + r1) / 2, 8)],
            "invalidation": "clôture hors du range avec volume relatif > 1.5",
            "supporting": [f"ADX {a['indicators'].get('adx')}", *[p for p in a["phases"] if p in ("consolidation", "low_volatility")]],
            "contradicting": [p for p in a["phases"] if p in ("uptrend", "downtrend", "high_volatility")],
        },
    }
