"""Open interest and funding analysis. Interpretations are listed as POSSIBILITIES, never conclusions."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from app.connectors.base import FundingPoint, OIPoint

OI_QUADRANTS = {
    ("up", "up"): {
        "label": "Prix ↑ + OI ↑",
        "readings": [
            "Nouvelles positions ouvertes dans le sens de la hausse (longs agressifs).",
            "Possible aussi : shorts qui s'ouvrent contre le mouvement (à recouper avec le funding et le CVD).",
        ],
        "bias": 1,
    },
    ("down", "up"): {
        "label": "Prix ↓ + OI ↑",
        "readings": [
            "Nouvelles positions vendeuses (shorts agressifs).",
            "Possible aussi : longs qui renforcent à la baisse (risque de liquidations en cascade si le support cède).",
        ],
        "bias": -1,
    },
    ("up", "down"): {
        "label": "Prix ↑ + OI ↓",
        "readings": [
            "Hausse portée par des fermetures de shorts (short covering / squeeze).",
            "Mouvement parfois moins durable faute de nouvelles positions acheteuses.",
        ],
        "bias": 0.3,
    },
    ("down", "down"): {
        "label": "Prix ↓ + OI ↓",
        "readings": [
            "Baisse portée par des fermetures / liquidations de longs (deleveraging).",
            "Une fois le levier purgé, la pression vendeuse peut s'épuiser.",
        ],
        "bias": -0.3,
    },
}


def oi_analysis(oi: list[OIPoint], closes_by_ts: dict[int, float] | None, current_price: float) -> dict[str, Any]:
    if len(oi) < 13:
        return {"available": False}
    vals = np.array([p.open_interest for p in oi])
    out: dict[str, Any] = {"available": True, "current": float(vals[-1]), "series": [{"ts": p.ts, "oi": p.open_interest} for p in oi[-144:]]}
    # assumes 5-minute points
    for label, n in (("1h", 12), ("4h", 48), ("24h", 288)):
        if len(vals) > n:
            out[f"change_{label}_pct"] = round((vals[-1] / vals[-n - 1] - 1) * 100, 3)
    # quadrant over 1h, using the price at the matching timestamp if available
    ch_oi = out.get("change_1h_pct")
    p_then = None
    if closes_by_ts:
        target = oi[-13].ts
        nearest = min(closes_by_ts, key=lambda ts: abs(ts - target))
        if abs(nearest - target) <= 10 * 60 * 1000:
            p_then = closes_by_ts[nearest]
    if ch_oi is not None and p_then:
        ch_p = (current_price / p_then - 1) * 100
        out["price_change_1h_pct"] = round(ch_p, 3)
        # ignore tiny moves: treat < 0.15% as flat
        if abs(ch_oi) >= 0.3 and abs(ch_p) >= 0.15:
            q = OI_QUADRANTS[("up" if ch_p > 0 else "down", "up" if ch_oi > 0 else "down")]
            out["quadrant"] = {**q, "oi_change_pct": ch_oi, "price_change_pct": round(ch_p, 3)}
        else:
            out["quadrant"] = {"label": "Pas de variation significative", "readings": ["OI et/ou prix quasi stables sur 1h."], "bias": 0}
        # divergence: price new high while OI falling (or new low with OI falling)
    return out


def funding_analysis(
    current: dict[str, dict[str, float | None]], history: list[FundingPoint], interval_h: float = 8.0
) -> dict[str, Any]:
    """current: venue -> {rate, interval_h}. history: primary-venue funding history."""
    out: dict[str, Any] = {"by_venue": {}}
    norm8h = {}
    for venue, d in current.items():
        rate, ih = d.get("rate"), d.get("interval_h") or 8.0
        if rate is None:
            continue
        r8 = rate * (8.0 / ih)  # normalise to an 8h-equivalent so venues are comparable
        norm8h[venue] = r8
        out["by_venue"][venue] = {
            "rate": rate,
            "interval_h": ih,
            "rate_8h_equiv_pct": round(r8 * 100, 5),
            "annualized_pct": round(rate * (24 / ih) * 365 * 100, 2),
        }
    if len(norm8h) >= 2:
        out["cross_venue_spread_8h_pct"] = round((max(norm8h.values()) - min(norm8h.values())) * 100, 5)
    if len(history) >= 20:
        h = np.array([p.rate for p in history])
        mu, sd = float(h.mean()), float(h.std())
        last = h[-1]
        z = (last - mu) / sd if sd > 0 else 0.0
        out["history"] = [{"ts": p.ts, "rate": p.rate} for p in history[-60:]]
        out["mean"] = mu
        out["zscore"] = round(z, 2)
        out["positive_share_pct"] = round(float((h > 0).mean() * 100), 1)
    avg8 = float(np.mean(list(norm8h.values()))) if norm8h else None
    out["avg_8h_equiv_pct"] = round(avg8 * 100, 5) if avg8 is not None else None
    # crowding: 0.01%/8h is the common neutral baseline
    crowd = None
    if avg8 is not None:
        if avg8 >= 0.0005 or (out.get("zscore") or 0) >= 2.5:
            crowd = "longs_crowded"
        elif avg8 <= -0.0002 or (out.get("zscore") or 0) <= -2.5:
            crowd = "shorts_crowded"
    out["crowding"] = crowd
    out["crowding_note"] = {
        "longs_crowded": "Funding élevé: les longs paient cher, positionnement possiblement surchargé à l'achat (risque de long squeeze).",
        "shorts_crowded": "Funding négatif: les shorts paient, positionnement possiblement surchargé à la vente (risque de short squeeze).",
        None: "Funding dans une zone normale.",
    }[crowd]
    return out


def basis(mark: float | None, index: float | None) -> float | None:
    if not mark or not index:
        return None
    b = (mark / index - 1) * 100
    return round(b, 4) if math.isfinite(b) else None
