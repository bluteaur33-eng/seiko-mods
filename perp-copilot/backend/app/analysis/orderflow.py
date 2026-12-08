"""Order book and live trade-flow analytics."""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from app.connectors.base import Liquidation, OrderBook, Trade


# ----------------------------------------------------------------------------- order book
def book_metrics(book: OrderBook, wall_mult: float = 5.0, depth_pcts: tuple[float, ...] = (0.1, 0.5, 1.0)) -> dict[str, Any]:
    if not book.bids or not book.asks:
        return {"available": False}
    bb, ba = book.bids[0][0], book.asks[0][0]
    mid = (bb + ba) / 2
    out: dict[str, Any] = {
        "available": True,
        "venue": book.venue,
        "ts": book.ts,
        "best_bid": bb,
        "best_ask": ba,
        "mid": mid,
        "spread_bps": round((ba - bb) / mid * 1e4, 3),
        "depth": {},
    }
    for pct in depth_pcts:
        lo, hi = mid * (1 - pct / 100), mid * (1 + pct / 100)
        bid_q = sum(q for p, q in book.bids if p >= lo)
        ask_q = sum(q for p, q in book.asks if p <= hi)
        tot = bid_q + ask_q
        out["depth"][f"{pct}%"] = {
            "bid": round(bid_q, 4),
            "ask": round(ask_q, 4),
            "bid_usd": round(sum(p * q for p, q in book.bids if p >= lo), 0),
            "ask_usd": round(sum(p * q for p, q in book.asks if p <= hi), 0),
            "imbalance": round((bid_q - ask_q) / tot, 4) if tot else 0.0,  # +1 all bids, -1 all asks
        }
    sizes = np.array([q for _, q in book.bids[:200]] + [q for _, q in book.asks[:200]])
    med = float(np.median(sizes)) if len(sizes) else 0.0
    walls = []
    for side, levels in (("bid", book.bids[:200]), ("ask", book.asks[:200])):
        for p, q in levels:
            if med > 0 and q >= wall_mult * med and abs(p / mid - 1) <= 0.02:
                walls.append({"side": side, "price": p, "size": q, "x_median": round(q / med, 1), "dist_pct": round((p / mid - 1) * 100, 3)})
    walls.sort(key=lambda w: -w["size"])
    out["walls"] = walls[:8]
    out["median_level_size"] = med
    return out


@dataclass
class WallTracker:
    """Tracks walls between snapshots to flag liquidity that is pulled before being traded.

    A wall that disappears while price never reached it is PULLED; repeated pulls on the
    same side are flagged as a *spoofing suspicion* (never as a proven fact).
    """

    prev: dict[tuple[str, float], float] = field(default_factory=dict)
    pulled: deque = field(default_factory=lambda: deque(maxlen=200))

    def update(self, metrics: dict[str, Any]) -> dict[str, Any]:
        if not metrics.get("available"):
            return {}
        cur = {(w["side"], w["price"]): w["size"] for w in metrics["walls"]}
        bb, ba, now = metrics["best_bid"], metrics["best_ask"], metrics["ts"]
        for (side, price), size in self.prev.items():
            if (side, price) in cur:
                continue
            reached = (side == "bid" and bb <= price) or (side == "ask" and ba >= price)
            if not reached:
                self.pulled.append({"ts": now, "side": side, "price": price, "size": size})
        self.prev = cur
        horizon = now - 10 * 60 * 1000
        recent = [p for p in self.pulled if p["ts"] >= horizon]
        by_side = {s: sum(1 for p in recent if p["side"] == s) for s in ("bid", "ask")}
        return {
            "pulled_last_10m": recent[-10:],
            "pulled_count": by_side,
            "spoofing_suspicion": {s: n >= 3 for s, n in by_side.items()},
            "note": "Suspicion basée sur des murs retirés sans être touchés. Indice, pas une preuve.",
        }


# ----------------------------------------------------------------------------- trade flow
@dataclass
class TradeFlow:
    """Rolling aggressive-flow statistics fed by the public trade stream of ONE venue."""

    venue: str
    symbol: str
    window_s: int = 3600
    trades: deque = field(default_factory=deque)
    liqs: deque = field(default_factory=deque)
    cvd_total: float = 0.0
    cvd_points: deque = field(default_factory=lambda: deque(maxlen=720))  # (ts, cvd) every 5s
    _last_point: int = 0

    def add_trade(self, t: Trade) -> None:
        signed = t.qty if t.aggressor == "buy" else -t.qty
        self.cvd_total += signed
        self.trades.append((t.ts, t.price, t.qty, signed))
        if t.ts - self._last_point >= 5000:
            self.cvd_points.append((t.ts, self.cvd_total))
            self._last_point = t.ts
        self._trim(t.ts)

    def add_liquidation(self, liq: Liquidation) -> None:
        self.liqs.append(liq)
        self._trim(liq.ts)

    def _trim(self, now: int) -> None:
        cutoff = now - self.window_s * 1000
        while self.trades and self.trades[0][0] < cutoff:
            self.trades.popleft()
        lcut = now - 24 * 3600 * 1000
        while self.liqs and self.liqs[0].ts < lcut:
            self.liqs.popleft()

    def snapshot(self, atr: float | None = None, now_ms: int | None = None) -> dict[str, Any]:
        now = now_ms or int(time.time() * 1000)
        out: dict[str, Any] = {"venue": self.venue, "symbol": self.symbol, "ts": now, "source": f"{self.venue} perp trade stream"}
        for label, secs in (("1m", 60), ("5m", 300), ("15m", 900), ("1h", 3600)):
            sel = [x for x in self.trades if x[0] >= now - secs * 1000]
            buy = sum(q for _, _, q, s in sel if s > 0)
            sell = sum(q for _, _, q, s in sel if s < 0)
            px = [p for _, p, _, _ in sel]
            out[label] = {
                "buy_volume": round(buy, 4),
                "sell_volume": round(sell, 4),
                "delta": round(buy - sell, 4),
                "trades": len(sel),
                "price_change": round(px[-1] - px[0], 6) if px else 0.0,
            }
        # large aggressive prints: > 99th percentile size of the window
        if len(self.trades) >= 200:
            sizes = np.array([q for _, _, q, _ in self.trades])
            thr = float(np.percentile(sizes, 99.5))
            out["large_trades"] = [
                {"ts": ts, "price": p, "qty": q, "side": "buy" if s > 0 else "sell"}
                for ts, p, q, s in list(self.trades)[-2000:]
                if q >= thr
            ][-15:]
            out["large_trade_threshold"] = thr
        out["absorption"] = absorption(out["5m"], atr)
        out["cvd_series"] = [{"ts": ts, "cvd": round(v, 3)} for ts, v in list(self.cvd_points)[-240:]]
        out["liquidations"] = liquidation_summary(list(self.liqs), now)
        return out


def absorption(window: dict[str, float], atr: float | None) -> dict[str, Any] | None:
    """Heavy aggressive selling with price not going down (or the mirror) => passive absorption."""
    if not atr or atr <= 0:
        return None
    tot = window["buy_volume"] + window["sell_volume"]
    if tot <= 0:
        return None
    imb = window["delta"] / tot
    move = window["price_change"] / atr
    if imb <= -0.25 and move >= -0.1:
        return {"type": "sell_absorption", "detail": "ventes agressives absorbées: le prix ne baisse pas", "delta_ratio": round(imb, 3)}
    if imb >= 0.25 and move <= 0.1:
        return {"type": "buy_absorption", "detail": "achats agressifs absorbés: le prix ne monte pas", "delta_ratio": round(imb, 3)}
    return None


def liquidation_summary(liqs: list[Liquidation], now: int) -> dict[str, Any]:
    out: dict[str, Any] = {"note": "Ordres de liquidation publics observés (flux exchange). Binance n'en diffuse qu'un par seconde: borne basse."}
    for label, secs in (("5m", 300), ("1h", 3600), ("24h", 86400)):
        sel = [x for x in liqs if x.ts >= now - secs * 1000]
        out[label] = {
            "long_usd": round(sum(x.price * x.qty for x in sel if x.side == "long"), 0),
            "short_usd": round(sum(x.price * x.qty for x in sel if x.side == "short"), 0),
            "count": len(sel),
        }
    # clusters: bucket observed liquidation prices (real events, not an estimated heatmap)
    recent = [x for x in liqs if x.ts >= now - 4 * 3600 * 1000]
    if recent:
        prices = np.array([x.price for x in recent])
        step = max(float(np.median(prices)) * 0.002, 1e-9)
        buckets: dict[float, dict] = {}
        for x in recent:
            b = round(round(x.price / step) * step, 6)
            d = buckets.setdefault(b, {"price": b, "long_usd": 0.0, "short_usd": 0.0})
            d[f"{x.side}_usd"] += x.price * x.qty
        out["observed_clusters_4h"] = sorted(buckets.values(), key=lambda d: -(d["long_usd"] + d["short_usd"]))[:8]
    out["recent"] = [x.__dict__ for x in liqs[-10:]]
    return out
