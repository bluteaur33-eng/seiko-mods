"""Read-only market endpoints. Everything is served from the worker's snapshots."""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Query

from app.cache import get_cache, k_analysis, k_derivs, k_flow, k_orderbook, k_ticker
from app.config import Settings, get_settings
from app.deps import require_admin

router = APIRouter(prefix="/api", tags=["market"], dependencies=[Depends(require_admin)])

LOOPS = ("tickers", "orderbook", "flows", "derivatives", "analysis", "paper", "news", "onchain")


def _check(inst: str, settings: Settings) -> str:
    inst = inst.upper()
    if inst not in [w.upper() for w in settings.watchlist]:
        raise HTTPException(404, "instrument not in watchlist")
    return inst


def _slim(a: dict) -> dict:
    """Analysis without heavy arrays, for list views."""
    tfs = {
        tf: {k: v for k, v in d.items() if k in ("timeframe", "available", "trend", "trend_score", "phases")}
        for tf, d in (a.get("timeframes") or {}).items()
    }
    return {
        "instrument": a["instrument"],
        "generated_at": a["generated_at"],
        "multi_timeframe": a["multi_timeframe"],
        "regime": a["regime"],
        "scores": {k: a["scores"][k] for k in ("long", "short", "coverage_pct", "disclaimer")},
        "timeframes": tfs,
        "signals": [{k: s[k] for k in ("direction", "status", "timeframe", "score", "strategy")} for s in a["signals"]],
        "no_trade": a["no_trade"],
    }


@router.get("/instruments")
async def instruments(settings: Settings = Depends(get_settings)):
    return settings.watchlist


@router.get("/dashboard")
async def dashboard(settings: Settings = Depends(get_settings)):
    c = get_cache()
    out = []
    for inst in settings.watchlist:
        tick = await c.get_json(k_ticker(inst, settings.primary_venue))
        if tick is None:  # fall back to any venue, clearly labelled
            for v in settings.enabled_venues:
                tick = await c.get_json(k_ticker(inst, v))
                if tick:
                    break
        a = await c.get_json(k_analysis(inst))
        d = await c.get_json(k_derivs(inst)) or {}
        f = await c.get_json(k_flow(inst)) or {}
        out.append(
            {
                "instrument": inst,
                "ticker": tick,
                "analysis": _slim(a) if a else None,
                "open_interest": (d.get("oi") or {}).get("current"),
                "oi_change_1h_pct": (d.get("oi") or {}).get("change_1h_pct"),
                "funding": (d.get("funding") or {}).get("by_venue"),
                "cvd_15m_delta": (f.get("15m") or {}).get("delta"),
                "flow_source": f.get("source"),
                "liquidations_1h": (f.get("liquidations") or {}).get("1h"),
            }
        )
    return {"primary_venue": settings.primary_venue, "items": out, "server_time": int(time.time() * 1000)}


@router.get("/market/{instrument}/tickers")
async def tickers(instrument: str, settings: Settings = Depends(get_settings)):
    inst = _check(instrument, settings)
    c = get_cache()
    res = {}
    for v in settings.enabled_venues:
        res[v] = await c.get_json(k_ticker(inst, v)) or await c.get_json(k_ticker(inst, v) + ":error")
    return res


@router.get("/market/{instrument}/analysis")
async def analysis(instrument: str, timeframe: str | None = Query(default=None), settings: Settings = Depends(get_settings)):
    inst = _check(instrument, settings)
    a = await get_cache().get_json(k_analysis(inst))
    if a is None:
        raise HTTPException(503, "analysis not available yet (worker warming up or data source unreachable)")
    if timeframe:
        tf = a["timeframes"].get(timeframe)
        if tf is None:
            raise HTTPException(404, "timeframe not analysed")
        return tf
    return a


@router.get("/market/{instrument}/orderflow")
async def orderflow(instrument: str, settings: Settings = Depends(get_settings)):
    inst = _check(instrument, settings)
    c = get_cache()
    a = await c.get_json(k_analysis(inst)) or {}
    deltas = {tf: (d.get("delta") or {}) for tf, d in (a.get("timeframes") or {}).items()}
    vp = {tf: d.get("volume_profile") for tf, d in (a.get("timeframes") or {}).items()}
    return {
        "orderbook": await c.get_json(k_orderbook(inst)),
        "flow": await c.get_json(k_flow(inst)),
        "derivatives": await c.get_json(k_derivs(inst)),
        "candle_delta": deltas,
        "volume_profile": vp,
        "liquidity_pools": {tf: d.get("structure", {}).get("liquidity_pools") for tf, d in (a.get("timeframes") or {}).items() if d.get("available")},
        "heatmap": {"available": False, "reason": "Aucune source publique fiable de heatmap de liquidations n'est branchée. Seules les liquidations réellement observées sont affichées."},
    }


@router.get("/onchain/solana")
async def onchain():
    c = get_cache()
    return {"ecosystem": await c.get_json("onchain:solana"), "wallet_moves": await c.get_json("onchain:moves") or []}


@router.get("/health/data")
async def data_health():
    c = get_cache()
    return {loop: await c.get_json(f"health:{loop}") for loop in LOOPS} | {"news_feed_errors": await c.get_json("news:feed_errors")}
