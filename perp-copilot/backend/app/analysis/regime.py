"""Market regime classification from the 1h / 4h reads."""
from __future__ import annotations

from typing import Any

LABELS = {
    "strong_bullish": "Strong Bullish",
    "bullish": "Bullish",
    "neutral": "Neutral",
    "bearish": "Bearish",
    "strong_bearish": "Strong Bearish",
}


def classify(tfs: dict[str, dict], mtf: dict) -> dict[str, Any]:
    base = tfs.get("1h") if tfs.get("1h", {}).get("available") else tfs.get("15m", {})
    htf = tfs.get("4h") if tfs.get("4h", {}).get("available") else base
    if not base or not base.get("available"):
        return {"available": False}
    tags: list[str] = []
    direction = mtf.get("trend", "neutral")
    adx = base["indicators"].get("adx") or 0
    atr_p = base["indicators"].get("atr_percentile")
    phases = set(base.get("phases", [])) | set((htf or {}).get("phases", []))
    sideways = adx < 20 and "consolidation" in base.get("phases", [])
    if sideways:
        tags.append("Sideways")
        direction = "neutral" if direction not in ("strong_bullish", "strong_bearish") else direction
    if "accumulation_hypothesis" in phases:
        tags.append("Accumulation")
    if "distribution_hypothesis" in phases:
        tags.append("Distribution")
    vol = "normal"
    if atr_p is not None:
        if atr_p >= 80:
            vol, _ = "high", tags.append("High Volatility")
        elif atr_p <= 20:
            vol, _ = "low", tags.append("Low Volatility")
    character = "sideways" if sideways else ("trending" if adx >= 25 else "transition")
    return {
        "available": True,
        "direction": direction,
        "label": LABELS.get(direction, "Neutral"),
        "tags": tags,
        "volatility": vol,
        "character": character,
        "adx_1h": adx,
        "note": "Accumulation / Distribution sont des hypothèses (range + CVD), pas des certitudes.",
    }


def strategy_fit(strategy: str, regime: dict) -> tuple[float, str]:
    """Confidence multiplier for a strategy given the regime (adapts the analysis to context)."""
    ch = regime.get("character", "transition")
    vol = regime.get("volatility", "normal")
    table = {
        "trend_pullback": {"trending": 1.0, "transition": 0.85, "sideways": 0.6},
        "breakout_retest": {"trending": 0.9, "transition": 0.85, "sideways": 0.7},
        "sweep_reversal": {"trending": 0.8, "transition": 0.9, "sideways": 0.95},
        "range_reversion": {"trending": 0.5, "transition": 0.75, "sideways": 1.0},
    }
    m = table.get(strategy, {}).get(ch, 0.8)
    if vol == "high":
        m *= 0.9
    why = f"stratégie {strategy} en régime {ch} / volatilité {vol}: x{m:.2f}"
    return m, why
