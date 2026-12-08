"""Pure orchestration of the analysis pipeline (no I/O: easy to test)."""
from __future__ import annotations

import time
from typing import Any

from app.analysis import regime as rg
from app.analysis import scenarios, scoring, signals
from app.analysis.trend import analyze_timeframe, multi_timeframe
from app.connectors.base import Candles


def run(
    instrument: str,
    venue: str,
    candles: dict[str, Candles],
    book: dict | None = None,
    flow: dict | None = None,
    derivs: dict | None = None,
    market_context: dict[str, float | None] | None = None,
    news_bias: dict | None = None,
) -> dict[str, Any]:
    tfs = {tf: analyze_timeframe(c) for tf, c in candles.items()}
    mtf = multi_timeframe(tfs)
    ctx = {
        "instrument": instrument,
        "venue": venue,
        "tfs": tfs,
        "mtf": mtf,
        "book": book,
        "flow": flow,
        "derivs": derivs,
        "market_context": market_context,
        "news_bias": news_bias,
    }
    regime = rg.classify(tfs, mtf)
    scores = scoring.score(ctx)
    det = signals.detect(ctx, scores, regime)
    return {
        "instrument": instrument,
        "analysis_venue": venue,
        "market": "perp",
        "generated_at": int(time.time() * 1000),
        "timeframes": tfs,
        "multi_timeframe": mtf,
        "regime": regime,
        "scores": scores,
        "signals": det["signals"],
        "no_trade": det["no_trade"],
        "scenarios": scenarios.build(ctx, scores),
    }
