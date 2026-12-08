"""Opportunity detection: WATCH / SETUP / CONFIRMED / NO TRADE.

Every price in a signal is derived from live candles of the analysis venue.
A signal is only emitted when a concrete structural setup exists; otherwise NO TRADE.
CONFIRMED never means the trade will work.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from app.analysis.regime import strategy_fit

WATCH_MIN, SETUP_MIN, CONFIRMED_MIN = 45.0, 60.0, 70.0
MIN_RR_TP2 = 1.5


@dataclass
class Candidate:
    direction: str  # long | short
    strategy: str
    timeframe: str
    entry_low: float
    entry_high: float
    stop: float
    reasons: list[str] = field(default_factory=list)
    quality: float = 60.0  # strategy-specific quality 0-100


def _sign(direction: str) -> int:
    return 1 if direction == "long" else -1


# ----------------------------------------------------------------------------- candidate generators
def _trend_pullback(a: dict, htf: dict, direction: str) -> Candidate | None:
    s = _sign(direction)
    want = ("bullish", "strong_bullish") if s > 0 else ("bearish", "strong_bearish")
    if htf.get("trend") not in want:
        return None
    ind, price, atr = a["indicators"], a["price"], a["indicators"]["atr"]
    e21, e50 = ind.get("ema21"), ind.get("ema50")
    if not (atr and e21 and e50):
        return None
    lo, hi = sorted((e21, e50))
    reasons = [f"tendance {htf['timeframe']} {htf['trend']}", f"zone de pullback EMA21–EMA50 ({a['timeframe']})"]
    # refine with an unfilled FVG / order block of the same direction overlapping the band
    d = "bullish" if s > 0 else "bearish"
    for z in a["structure"]["fvg"] + a["structure"]["order_blocks"]:
        if z["direction"] == d and z["bottom"] <= hi + 0.3 * atr and z["top"] >= lo - 0.3 * atr:
            lo, hi = min(lo, z["bottom"]), max(hi, z["top"])
            reasons.append(f"{'FVG' if 'from' not in z else 'order block'} {d} dans la zone")
            break
    if hi - lo > 1.5 * atr:  # zone too wide to be actionable: keep the part nearest to price
        lo, hi = (hi - 1.5 * atr, hi) if s > 0 else (lo, lo + 1.5 * atr)
    # price must be above the zone (long) and not too far: a pullback is pending or in progress
    dist = (price - hi) / atr if s > 0 else (lo - price) / atr
    if dist < -0.5 or dist > 2.5:
        return None
    swing_ext = [sw["price"] for sw in a["structure"]["swings"] if sw["kind"] == ("low" if s > 0 else "high")]
    if s > 0:
        stop = min(lo - 0.3 * atr, min([x for x in swing_ext if x < lo], default=lo - 0.3 * atr) - 0.1 * atr)
    else:
        stop = max(hi + 0.3 * atr, max([x for x in swing_ext if x > hi], default=hi + 0.3 * atr) + 0.1 * atr)
    q = 55 + (15 if htf["trend"].startswith("strong") else 0) + (10 if len(reasons) > 2 else 0)
    return Candidate(direction, "trend_pullback", a["timeframe"], lo, hi, stop, reasons, q)


def _breakout_retest(a: dict, direction: str) -> Candidate | None:
    s = _sign(direction)
    atr, price = a["indicators"]["atr"], a["price"]
    if not atr:
        return None
    ev = a["structure"]["last_events"]
    want = "bullish" if s > 0 else "bearish"
    recent = [e for e in ev if e["direction"] == want and e["kind"] == "BOS"]
    if not recent:
        return None
    lvl = recent[-1]["level"]
    if (price - lvl) * s < 0 or abs(price - lvl) > 2 * atr:  # already failed, or already ran away
        return None
    rvol = a["indicators"].get("relative_volume") or 0
    lo, hi = lvl - 0.25 * atr, lvl + 0.25 * atr
    stop = lvl - 1.0 * atr if s > 0 else lvl + 1.0 * atr
    reasons = [f"BOS {want} au-dessus/au-dessous de {lvl:.6g} ({a['timeframe']})", "entrée sur retest du niveau cassé"]
    q = 55 + (15 if rvol >= 1.5 else 0)
    if rvol >= 1.5:
        reasons.append(f"cassure avec volume relatif x{rvol}")
    return Candidate(direction, "breakout_retest", a["timeframe"], lo, hi, stop, reasons, q)


def _sweep_reversal(a: dict, direction: str) -> Candidate | None:
    s = _sign(direction)
    sw = a["structure"].get("sweep")
    atr = a["indicators"]["atr"]
    if not sw or not atr or sw["direction"] != ("bullish" if s > 0 else "bearish"):
        return None
    lvl, ext = sw["swept_level"], sw["extreme"]
    # entry around the reclaimed level
    lo, hi = (lvl - 0.2 * atr, lvl + 0.4 * atr) if s > 0 else (lvl - 0.4 * atr, lvl + 0.2 * atr)
    stop = ext - 0.2 * atr if s > 0 else ext + 0.2 * atr
    reasons = [f"sweep de liquidité {'sous' if s > 0 else 'au-dessus de'} {lvl:.6g} puis réintégration ({a['timeframe']})"]
    q = 60
    div = a.get("delta", {}).get("cvd_divergence")
    if div == ("bullish" if s > 0 else "bearish"):
        q += 15
        reasons.append(f"divergence CVD {div}")
    return Candidate(direction, "sweep_reversal", a["timeframe"], lo, hi, stop, reasons, q)


def _range_reversion(a: dict, regime: dict, direction: str) -> Candidate | None:
    if regime.get("character") != "sideways":
        return None
    s = _sign(direction)
    atr, price = a["indicators"]["atr"], a["price"]
    r = a["structure"]["range_20"]
    vp = a.get("volume_profile") or {}
    if not atr or r["high"] - r["low"] < 2 * atr:
        return None
    edge = max(r["low"], vp.get("val") or r["low"]) if s > 0 else min(r["high"], vp.get("vah") or r["high"])
    if abs(price - edge) > 1.0 * atr:
        return None
    lo, hi = (r["low"], edge + 0.2 * atr) if s > 0 else (edge - 0.2 * atr, r["high"])
    stop = r["low"] - 0.5 * atr if s > 0 else r["high"] + 0.5 * atr
    reasons = [f"marché latéral: {'bas' if s > 0 else 'haut'} de range {r['low']:.6g}–{r['high']:.6g} ({a['timeframe']})"]
    if vp:
        reasons.append(f"{'VAL' if s > 0 else 'VAH'} du volume profile")
    return Candidate(direction, "range_reversion", a["timeframe"], lo, hi, stop, reasons, 55)


# ----------------------------------------------------------------------------- targets
def _targets(c: Candidate, analyses: list[dict]) -> tuple[list[float], list[str]]:
    s = _sign(c.direction)
    entry = (c.entry_low + c.entry_high) / 2
    risk = abs(entry - c.stop)
    cands: list[tuple[float, str]] = []
    for a in analyses:
        if not a.get("available"):
            continue
        st = a["structure"]
        for lv in st["resistances" if s > 0 else "supports"]:
            cands.append((lv["price"], f"{'résistance' if s > 0 else 'support'} {a['timeframe']}"))
        for p in st["liquidity_pools"]:
            if (s > 0) == p["side"].startswith("buy"):
                cands.append((p["price"], f"liquidité estimée {a['timeframe']}"))
        vp = a.get("volume_profile") or {}
        for k in ("poc", "vah", "val"):
            if vp.get(k):
                cands.append((vp[k], f"{k.upper()} {a['timeframe']}"))
    # keep levels at least 0.8R away in the trade direction, sorted by distance
    pts = sorted({(round(p, 8), why) for p, why in cands if (p - entry) * s >= 0.8 * risk}, key=lambda x: (x[0] - entry) * s)
    tps: list[float] = []
    notes: list[str] = []
    for p, why in pts:
        if not tps or abs(p - tps[-1]) >= 0.5 * risk:
            tps.append(p)
            notes.append(why)
        if len(tps) == 3:
            break
    for mult in (1.5, 2.5, 4.0):
        if len(tps) >= 3:
            break
        p = entry + s * mult * risk
        if not tps or (p - tps[-1]) * s >= 0.5 * risk:
            tps.append(p)
            notes.append(f"{mult}R (aucun niveau structurel plus proche)")
    return tps[:3], notes[:3]


def _rr(c: Candidate, tps: list[float]) -> list[float]:
    entry = (c.entry_low + c.entry_high) / 2
    risk = abs(entry - c.stop)
    return [round(abs(tp - entry) / risk, 2) if risk > 0 else 0.0 for tp in tps]


# ----------------------------------------------------------------------------- trigger
def _trigger(direction: str, ltf: dict | None, c: Candidate) -> tuple[bool, str]:
    """LTF (5m) confirmation: close back in the trade direction inside/after the zone, with delta agreeing."""
    if not ltf or not ltf.get("available"):
        return False, "pas de données 5m"
    ch = ltf["chart"]
    s = _sign(direction)
    o, h, l, cl = ch["o"][-2], ch["h"][-2], ch["l"][-2], ch["c"][-2]  # last CLOSED 5m candle
    prev_h, prev_l = ch["h"][-3], ch["l"][-3]
    touched = l <= c.entry_high if s > 0 else h >= c.entry_low
    closes_ok = (cl > prev_h and cl > o) if s > 0 else (cl < prev_l and cl < o)
    d = ltf.get("delta", {})
    delta_ok = (d.get("last_delta") or 0) * s > 0 if d.get("available") else True
    evs = ltf["structure"]["last_events"]
    choch = bool(evs) and evs[-1]["kind"] == "CHoCH" and evs[-1]["direction"] == ("bullish" if s > 0 else "bearish")
    if touched and ((closes_ok and delta_ok) or choch):
        return True, "déclencheur 5m: " + ("CHoCH" if choch else "clôture de reprise avec delta favorable")
    return False, "en attente du déclencheur 5m (réaction dans la zone)"


# ----------------------------------------------------------------------------- main
def detect(ctx: dict[str, Any], scores: dict[str, Any], regime: dict[str, Any]) -> dict[str, Any]:
    tfs = ctx["tfs"]
    out: list[dict] = []
    rejected: list[str] = []
    for setup_tf, htf_tf in (("15m", "1h"), ("1h", "4h")):
        a, htf = tfs.get(setup_tf, {}), tfs.get(htf_tf, {})
        if not a.get("available"):
            rejected.append(f"{setup_tf}: données indisponibles")
            continue
        for direction in ("long", "short"):
            gens = [
                _trend_pullback(a, htf, direction) if htf.get("available") else None,
                _breakout_retest(a, direction),
                _sweep_reversal(a, direction),
                _range_reversion(a, regime, direction),
            ]
            for c in filter(None, gens):
                sig = _evaluate(c, ctx, scores, regime, [a, htf])
                if sig.get("status"):
                    out.append(sig)
                else:
                    rejected.append(sig["rejected"])
    # keep the best signal per (direction, timeframe)
    best: dict[tuple[str, str], dict] = {}
    for s in out:
        k = (s["direction"], s["timeframe"])
        if k not in best or s["score"] > best[k]["score"]:
            best[k] = s
    signals = sorted(best.values(), key=lambda s: -s["score"])
    no_trade = None
    if not signals:
        no_trade = {
            "status": "NO_TRADE",
            "why": [
                f"score LONG {scores['long']}/100, score SHORT {scores['short']}/100",
                *(rejected[:6] or ["aucune configuration structurelle exploitable détectée"]),
            ],
            "advice": "Attendre: pas de configuration avec un niveau d'entrée, un stop logique et un R/R suffisant.",
        }
    return {"signals": signals, "no_trade": no_trade}


def _evaluate(c: Candidate, ctx: dict, scores: dict, regime: dict, analyses: list[dict]) -> dict:
    s = _sign(c.direction)
    entry = (c.entry_low + c.entry_high) / 2
    risk = abs(entry - c.stop)
    atr = analyses[0]["indicators"]["atr"]
    tag = f"{c.strategy}/{c.direction}/{c.timeframe}"
    if risk <= 0 or not atr or risk < 0.4 * atr or risk > 4 * atr or (c.stop - entry) * s >= 0:
        return {"rejected": f"{tag}: stop incohérent (distance {risk:.4g}, ATR {atr})"}
    tps, tp_notes = _targets(c, analyses)
    rr = _rr(c, tps)
    if len(rr) < 2 or rr[1] < MIN_RR_TP2:
        return {"rejected": f"{tag}: R/R insuffisant ({rr})"}
    dir_score = scores["long" if s > 0 else "short"]
    fit, fit_why = strategy_fit(c.strategy, regime)
    setup_score = round((0.7 * dir_score + 0.3 * c.quality) * fit, 1)
    if setup_score < WATCH_MIN:
        return {"rejected": f"{tag}: score {setup_score} < {WATCH_MIN}"}

    price = analyses[0]["price"]
    dist_atr = (price - c.entry_high) / atr if s > 0 else (c.entry_low - price) / atr
    in_zone = c.entry_low - 0.1 * atr <= price <= c.entry_high + 0.1 * atr
    triggered, trig_why = _trigger(c.direction, ctx["tfs"].get("5m"), c)
    if setup_score >= CONFIRMED_MIN and triggered and (in_zone or abs(dist_atr) <= 0.5):
        status = "CONFIRMED"
    elif setup_score >= SETUP_MIN and dist_atr <= 1.0:
        status = "SETUP"
    else:
        status = "WATCH"

    comps = scores["components"]
    support = [f"{k}: {v['why']}" for k, v in comps.items() if v["value"] is not None and v["value"] * s > 0.15]
    against = [f"{k}: {v['why']}" for k, v in comps.items() if v["value"] is not None and v["value"] * s < -0.15]
    if regime.get("volatility") == "high":
        against.append("volatilité élevée: mèches et slippage plus probables")
    invalidation = [
        f"clôture {c.timeframe} {'sous' if s > 0 else 'au-dessus de'} {c.stop:.6g} (stop indicatif)",
        f"retournement de la tendance {analyses[1].get('timeframe', 'HTF')} (CHoCH contraire)" if analyses[1].get("available") else "retournement de tendance HTF",
        "flux agressif qui s'inverse nettement (delta 15m opposé) avant l'entrée",
    ]
    if c.strategy == "breakout_retest":
        invalidation.insert(0, "réintégration franche sous/au-dessus du niveau cassé (faux breakout)")
    return {
        "instrument": ctx["instrument"],
        "venue": ctx["venue"],
        "direction": c.direction.upper(),
        "status": status,
        "strategy": c.strategy,
        "timeframe": c.timeframe,
        "entry_low": round(c.entry_low, 8),
        "entry_high": round(c.entry_high, 8),
        "stop_loss": round(c.stop, 8),
        "take_profits": [round(x, 8) for x in tps],
        "tp_basis": tp_notes,
        "risk_reward": rr,
        "score": setup_score,
        "score_detail": {"direction_score": dir_score, "strategy_quality": c.quality, "regime_fit": fit, "regime_fit_why": fit_why},
        "justification": c.reasons + support,
        "contradictions": against,
        "invalidation": invalidation,
        "trigger": trig_why,
        "price_at_detection": price,
        "distance_to_zone_atr": round(dist_atr, 2),
        "disclaimer": "Aide à la décision. Aucun ordre n'est passé. CONFIRMED ne garantit pas le résultat.",
    }


def fingerprint(sig: dict) -> str:
    """Stable identity of a setup across refreshes (zone bucketed to ~0.5% so small drifts keep the id)."""
    mid = (sig["entry_low"] + sig["entry_high"]) / 2
    bucket = round(math.log(mid) / 0.005) if mid > 0 else 0
    return f"{sig['instrument']}|{sig['direction']}|{sig['strategy']}|{sig['timeframe']}|{bucket}"
