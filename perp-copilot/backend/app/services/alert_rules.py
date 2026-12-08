"""Pure rules turning analysis snapshots into alert specs. Each spec explains WHY it fired."""
from __future__ import annotations

from typing import Any

AlertSpec = dict[str, Any]


def _spec(kind: str, priority: str, inst: str, title: str, body: str, reason: str, key: str, cooldown: int = 30) -> AlertSpec:
    return {
        "kind": kind, "priority": priority, "instrument": inst, "title": title, "body": body,
        "reason": reason, "dedup_key": f"{kind}:{inst}:{key}", "cooldown_minutes": cooldown,
    }


def market_alerts(inst: str, prev: dict | None, cur: dict, flow: dict | None, derivs: dict | None) -> list[AlertSpec]:
    out: list[AlertSpec] = []
    tfs = cur.get("timeframes", {})
    ptfs = (prev or {}).get("timeframes", {})
    name = inst.split("-")[0]

    for tf in ("15m", "1h"):
        a, p = tfs.get(tf, {}), ptfs.get(tf, {})
        if not a.get("available"):
            continue
        phases, pphases = set(a["phases"]), set(p.get("phases", []))
        for ph, label in (("potential_breakout", "Breakout potentiel"), ("potential_breakdown", "Breakdown potentiel")):
            if ph in phases and ph not in pphases:
                r = a["structure"]["range_20"]
                out.append(_spec("breakout", "medium", inst, f"{name} {tf}: {label}",
                                 f"Prix proche de la borne du range {r['low']:.6g}–{r['high']:.6g} après compression.",
                                 "Consolidation/compression de volatilité + prix à < 0,3 ATR de la borne du range 20 bougies.", f"{tf}:{ph}", 60))
        rvol = a["indicators"].get("relative_volume") or 0
        if rvol >= 3:
            out.append(_spec("volume_spike", "medium", inst, f"{name} {tf}: volume anormal x{rvol}",
                             f"Volume de la dernière bougie close = {rvol}x la moyenne 20.",
                             "Volume relatif ≥ 3.", f"{tf}", 30))
        div = a.get("delta", {}).get("cvd_divergence")
        if div and div != p.get("delta", {}).get("cvd_divergence"):
            out.append(_spec("cvd_divergence", "medium", inst, f"{name} {tf}: divergence CVD {div}",
                             "Le prix et le CVD ne confirment pas le même mouvement.",
                             "Nouveau plus haut/bas de prix sur 20 bougies non confirmé par le CVD.", f"{tf}:{div}", 60))
        sw = a["structure"].get("sweep")
        psw = p.get("structure", {}).get("sweep") if p.get("available") else None
        if sw and (not psw or psw.get("swept_level") != sw["swept_level"]):
            out.append(_spec("liquidity_sweep", "high", inst, f"{name} {tf}: sweep de liquidité {sw['direction']}",
                             f"Niveau {sw['swept_level']:.6g} balayé puis réintégré.",
                             "Mèche au-delà d'un swing confirmé suivie d'une clôture de retour dans le range.", f"{tf}:{sw['swept_level']:.6g}", 120))

    mtf, pmtf = cur.get("multi_timeframe", {}), (prev or {}).get("multi_timeframe", {})
    if prev and mtf.get("trend") and pmtf.get("trend") and mtf["trend"] != pmtf["trend"]:
        out.append(_spec("trend_change", "medium", inst, f"{name}: tendance {pmtf['trend']} → {mtf['trend']}",
                         f"Alignement: {mtf.get('alignment')}.", "Changement de l'étiquette de tendance multi-timeframe.",
                         mtf["trend"], 120))
    rg, prg = cur.get("regime", {}), (prev or {}).get("regime", {})
    if prev and rg.get("label") and prg.get("label") and (rg["label"], rg.get("character")) != (prg["label"], prg.get("character")):
        out.append(_spec("regime_change", "low", inst, f"{name}: régime {rg['label']} / {rg.get('character')}",
                         ", ".join(rg.get("tags", [])) or "-", "Changement de régime de marché détecté.", f"{rg['label']}:{rg.get('character')}", 240))

    oi = (derivs or {}).get("oi") or {}
    ch = oi.get("change_1h_pct")
    if ch is not None and abs(ch) >= 3:
        q = (oi.get("quadrant") or {}).get("label", "")
        out.append(_spec("open_interest", "medium", inst, f"{name}: OI {ch:+.1f}% en 1h", q,
                         "Variation d'open interest ≥ 3% sur 1h.", "up" if ch > 0 else "down", 60))
    fund = (derivs or {}).get("funding") or {}
    if fund.get("crowding"):
        out.append(_spec("funding", "medium", inst, f"{name}: funding extrême", fund["crowding_note"],
                         f"Funding moyen 8h {fund.get('avg_8h_equiv_pct')}% / z-score {fund.get('zscore')}.", fund["crowding"], 240))

    liq = (flow or {}).get("liquidations") or {}
    l5, l1h = liq.get("5m"), liq.get("1h")
    if l5 and l1h:
        tot5 = l5["long_usd"] + l5["short_usd"]
        avg5 = (l1h["long_usd"] + l1h["short_usd"]) / 12
        if tot5 >= 250_000 and tot5 >= 4 * max(avg5, 1):
            side = "longs" if l5["long_usd"] > l5["short_usd"] else "shorts"
            out.append(_spec("liquidations", "high", inst, f"{name}: liquidations importantes ({side})",
                             f"{tot5/1e6:.2f} M$ liquidés en 5 min (observés).",
                             "Liquidations 5 min ≥ 250k$ et ≥ 4x la moyenne horaire.", side, 30))
    return out


def signal_alert(sig: dict, previous_status: str | None) -> AlertSpec | None:
    order = {"WATCH": 1, "SETUP": 2, "CONFIRMED": 3}
    if previous_status and order.get(sig["status"], 0) <= order.get(previous_status, 0):
        return None
    prio = {"WATCH": "low", "SETUP": "medium", "CONFIRMED": "high"}[sig["status"]]
    name = sig["instrument"].split("-")[0]
    return _spec(
        "signal", prio, sig["instrument"],
        f"{name} {sig['direction']} {sig['status']} ({sig['timeframe']})",
        f"Zone {sig['entry_low']:.6g}–{sig['entry_high']:.6g}, SL {sig['stop_loss']:.6g}, score {sig['score']}/100",
        "; ".join(sig["justification"][:4]),
        f"{sig['direction']}:{sig['strategy']}:{sig['timeframe']}:{sig['status']}",
        120,
    )
