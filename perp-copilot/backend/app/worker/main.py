"""24/7 market worker: collects public data, runs the analysis, persists signals, raises alerts.

Run: python -m app.worker.main
It never places, modifies or cancels any order: it has no code able to do so.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import select

from app import db as dbm
from app.analysis import engine
from app.analysis.derivatives import basis, funding_analysis, oi_analysis
from app.analysis.orderflow import TradeFlow, WallTracker, book_metrics
from app.analysis.signals import fingerprint
from app.cache import CH_LIVE, Cache, RedisCache, k_analysis, k_derivs, k_flow, k_orderbook, k_ticker, set_cache
from app.config import Settings, get_settings
from app.connectors.base import Candles, Liquidation, Trade
from app.connectors.registry import build_connectors
from app.connectors.streams import binance_stream, bybit_stream
from app.instruments import Instrument
from app.logging_setup import setup_logging
from app.models import NewsItem, PaperTrade, Signal
from app.services import alert_rules, news as news_svc, onchain, paper
from app.services.alerts import raise_alert

log = logging.getLogger("worker")

# how often each timeframe is refetched (seconds)
REFRESH = {"1m": 30, "5m": 30, "15m": 60, "1h": 120, "4h": 600, "1d": 1800}
MISSES_BEFORE_EXPIRY = 3


class Worker:
    def __init__(self, settings: Settings, cache: Cache, http: httpx.AsyncClient) -> None:
        self.s = settings
        self.cache = cache
        self.http = http
        self.conn = build_connectors(settings, http)
        self.instruments = [Instrument.parse(k) for k in settings.watchlist]
        # SOL first, but BTC/ETH analysed before the others so they can serve as context
        self.instruments.sort(key=lambda i: (i.base not in ("BTC", "ETH"), i.key))
        self.flows: dict[tuple[str, str], TradeFlow] = {}
        self.walls: dict[str, WallTracker] = {}
        self.candles: dict[tuple[str, str], tuple[float, Candles]] = {}
        self.prev_analysis: dict[str, dict] = {}
        self.mtf_scores: dict[str, float | None] = {}
        self.signal_misses: dict[int, int] = {}
        self.price_range: dict[str, tuple[float, float]] = {}  # high/low since last paper step
        self.recent_news: list[dict] = []
        self.wallet_balances: dict[str, float] = {}

    # ------------------------------------------------------------------ helpers
    async def _health(self, loop: str, ok: bool, err: str | None = None) -> None:
        key = f"health:{loop}"
        cur = await self.cache.get_json(key) or {}
        now = int(time.time() * 1000)
        cur.update({"last_run": now, "ok": ok})
        if ok:
            cur["last_ok"] = now
        else:
            cur["last_error"] = err
            cur["last_error_at"] = now
        await self.cache.set_json(key, cur)

    async def _every(self, name: str, interval: float, fn) -> None:
        while True:
            t0 = time.monotonic()
            try:
                await fn()
                await self._health(name, True)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.exception("loop %s failed", name)
                await self._health(name, False, f"{type(e).__name__}: {e}")
            await asyncio.sleep(max(1.0, interval - (time.monotonic() - t0)))

    def primary(self):
        return self.conn[self.s.primary_venue]

    def _track_price(self, key: str, price: float) -> None:
        hi, lo = self.price_range.get(key, (price, price))
        self.price_range[key] = (max(hi, price), min(lo, price))

    # ------------------------------------------------------------------ tickers
    async def tickers(self) -> None:
        hl_ctx = None
        failures: list[str] = []
        for inst in self.instruments:
            for venue, c in self.conn.items():
                sym = inst.symbol(venue)
                if not sym:
                    continue
                try:
                    if venue == "hyperliquid":
                        from app.connectors.hyperliquid import ticker_from_ctx

                        hl_ctx = hl_ctx or await c.all_contexts()
                        if sym not in hl_ctx:
                            continue
                        t = ticker_from_ctx(sym, hl_ctx[sym])
                    else:
                        t = await c.ticker(sym)
                except Exception as e:
                    log.warning("ticker %s %s: %s", venue, sym, e)
                    failures.append(f"{venue}/{sym}: {e}")
                    await self.cache.set_json(k_ticker(inst.key, venue) + ":error", {"error": str(e), "ts": int(time.time() * 1000)}, ttl=600)
                    continue
                d = t.dict() | {"instrument": inst.key, "venue_kind": "dex" if venue == "hyperliquid" else "cex", "basis_pct": basis(t.mark, t.index)}
                await self.cache.set_json(k_ticker(inst.key, venue), d, ttl=120)
                if venue == self.s.primary_venue:
                    self._track_price(inst.key, t.last)
                    await self.cache.publish(CH_LIVE, {"type": "ticker", "instrument": inst.key, "last": t.last, "mark": t.mark, "ts": t.ts})
        if failures:  # surfaced in the app's data-source status
            raise RuntimeError(f"{len(failures)} ticker(s) failed: " + " | ".join(failures[:3]))

    # ------------------------------------------------------------------ order book
    async def orderbooks(self) -> None:
        for inst in self.instruments:
            sym = inst.symbol(self.s.primary_venue)
            if not sym:
                continue
            book = await self.primary().orderbook(sym)
            m = book_metrics(book)
            m["walls_dynamics"] = self.walls.setdefault(inst.key, WallTracker()).update(m)
            m["instrument"] = inst.key
            m["levels"] = {"bids": book.bids[:40], "asks": book.asks[:40]}
            await self.cache.set_json(k_orderbook(inst.key), m, ttl=60)

    # ------------------------------------------------------------------ trade streams
    async def streams(self) -> None:
        tasks = []
        if self.s.primary_venue in ("binance", "bybit"):
            v = self.s.primary_venue
            syms = [i.symbol(v) for i in self.instruments if i.symbol(v)]
            gen = binance_stream(self.s.binance_ws_url, syms) if v == "binance" else bybit_stream(self.s.bybit_ws_url, syms)
            tasks.append(self._consume(gen))
        await asyncio.gather(*tasks)

    async def _consume(self, gen) -> None:
        async for venue, sym, ev in gen:
            f = self.flows.setdefault((venue, sym), TradeFlow(venue, sym))
            if isinstance(ev, Trade):
                f.add_trade(ev)
                for inst in self.instruments:
                    if inst.symbol(venue) == sym:
                        self._track_price(inst.key, ev.price)
            elif isinstance(ev, Liquidation):
                f.add_liquidation(ev)

    async def publish_flows(self) -> None:
        v = self.s.primary_venue
        for inst in self.instruments:
            f = self.flows.get((v, inst.symbol(v) or ""))
            if not f:
                continue
            atr = (self.prev_analysis.get(inst.key, {}).get("timeframes", {}).get("5m", {}).get("indicators") or {}).get("atr")
            await self.cache.set_json(k_flow(inst.key), f.snapshot(atr) | {"instrument": inst.key}, ttl=120)

    # ------------------------------------------------------------------ derivatives
    async def derivatives(self) -> None:
        for inst in self.instruments:
            out: dict[str, Any] = {"instrument": inst.key, "ts": int(time.time() * 1000)}
            current = {}
            for venue in self.conn:
                t = await self.cache.get_json(k_ticker(inst.key, venue))
                if t:
                    current[venue] = {"rate": t["funding_rate"], "interval_h": t["funding_interval_h"]}
            # OI history: binance or bybit (hyperliquid has no public OI history)
            oi_src = self.s.primary_venue if self.s.primary_venue in ("binance", "bybit") else None
            hist, oi_points = [], []
            if oi_src and inst.symbol(oi_src):
                c = self.conn[oi_src]
                sym = inst.symbol(oi_src)
                oi_points = await c.open_interest_history(sym, "5m", 288 if oi_src == "binance" else 200)
                hist = await c.funding_history(sym, 100)
                out["oi_source"] = f"{oi_src} perp"
            elif "hyperliquid" in self.conn and inst.symbol("hyperliquid"):
                hist = await self.conn["hyperliquid"].funding_history(inst.symbol("hyperliquid"), 200)
            c5 = self.candles.get((inst.key, "5m"))
            closes = dict(zip(c5[1].time, c5[1].close)) if c5 else None
            price = c5[1].close[-1] if c5 else 0.0
            out["oi"] = oi_analysis(oi_points, closes, price) if oi_points else {"available": False}
            out["funding"] = funding_analysis(current, hist)
            out["funding"]["history_source"] = oi_src or "hyperliquid"
            if self.s.primary_venue == "binance" and inst.symbol("binance"):
                try:
                    out["long_short_accounts"] = (await self.conn["binance"].long_short_ratio(inst.symbol("binance")))[-12:]
                except Exception as e:
                    out["long_short_accounts_error"] = str(e)
            out["open_interest_by_venue"] = {
                v: (await self.cache.get_json(k_ticker(inst.key, v)) or {}).get("open_interest") for v in self.conn
            }
            await self.cache.set_json(k_derivs(inst.key), out, ttl=600)

    # ------------------------------------------------------------------ analysis
    async def _candles(self, inst: Instrument, tf: str) -> Candles | None:
        key = (inst.key, tf)
        cached = self.candles.get(key)
        if cached and time.time() - cached[0] < REFRESH[tf]:
            return cached[1]
        sym = inst.symbol(self.s.primary_venue)
        if not sym:
            return None
        c = await self.primary().candles(sym, tf, 500)
        self.candles[key] = (time.time(), c)
        return c

    async def analysis(self) -> None:
        failures: list[str] = []
        for inst in self.instruments:
            try:
                await self._analyze(inst)
            except Exception as e:
                log.exception("analysis %s failed", inst.key)
                failures.append(f"{inst.key}: {e}")
        if failures:
            raise RuntimeError(f"{len(failures)} analysis failure(s): " + " | ".join(failures[:3]))

    async def _analyze(self, inst: Instrument) -> None:
        candles = {}
        for tf in self.s.analysis_timeframes:
            c = await self._candles(inst, tf)
            if c is not None:
                candles[tf] = c
        if not candles:
            return
        book = await self.cache.get_json(k_orderbook(inst.key))
        flow = await self.cache.get_json(k_flow(inst.key))
        derivs = await self.cache.get_json(k_derivs(inst.key))
        ctx_assets = ["BTC", "ETH"] if inst.base not in ("BTC", "ETH") else [b for b in ("BTC", "ETH") if b != inst.base]
        mctx = {b: self.mtf_scores.get(b) for b in ctx_assets if self.mtf_scores.get(b) is not None}
        cutoff = datetime.now(timezone.utc) - timedelta(hours=6)
        nb = news_svc.news_bias([n for n in self.recent_news if n["published_at"] >= cutoff], inst.base)
        res = engine.run(inst.key, self.s.primary_venue, candles, book, flow, derivs, mctx or None, nb)
        res["data_sources"] = {
            "candles": f"{self.s.primary_venue} perp klines",
            "order_book": (book or {}).get("venue"),
            "trade_flow": (flow or {}).get("source"),
            "open_interest": (derivs or {}).get("oi_source"),
            "funding": list(((derivs or {}).get("funding") or {}).get("by_venue", {}).keys()),
            "market_context": list(mctx.keys()),
        }
        if inst.quote == "USDT":
            self.mtf_scores[inst.base] = res["multi_timeframe"].get("score")
        # slim copy (no chart arrays) for the dashboard list
        await self.cache.set_json(k_analysis(inst.key), res, ttl=900)
        await self.cache.publish(CH_LIVE, {"type": "analysis", "instrument": inst.key, "ts": res["generated_at"]})

        async with dbm.sessionmaker()() as db:
            await self._persist_signals(db, inst.key, res)
            for spec in alert_rules.market_alerts(inst.key, self.prev_analysis.get(inst.key), res, flow, derivs):
                await raise_alert(db, self.cache, self.s, http=self.http, **spec)
            await db.commit()
        self.prev_analysis[inst.key] = res

    async def _persist_signals(self, db, instrument: str, res: dict) -> None:
        active = (await db.execute(select(Signal).where(Signal.instrument == instrument, Signal.active.is_(True)))).scalars().all()
        by_fp = {s.fingerprint: s for s in active}
        seen: set[int] = set()
        price = next((a["price"] for a in res["timeframes"].values() if a.get("available")), None)
        for sig in res["signals"]:
            fp = fingerprint(sig)
            row = by_fp.get(fp)
            prev_status = row.status if row else None
            fields = dict(
                venue=sig["venue"], direction=sig["direction"], status=sig["status"], strategy=sig["strategy"],
                timeframe=sig["timeframe"], entry_low=sig["entry_low"], entry_high=sig["entry_high"],
                stop_loss=sig["stop_loss"], take_profits=sig["take_profits"], risk_reward=sig["risk_reward"],
                score=sig["score"], payload=sig,
            )
            if row is None:
                row = Signal(fingerprint=fp, instrument=instrument, **fields)
                db.add(row)
                await db.flush()
            else:
                order = {"WATCH": 1, "SETUP": 2, "CONFIRMED": 3}
                # status never silently downgrades while the setup is alive: keep the best reached
                if order[sig["status"]] < order[row.status]:
                    fields["status"] = row.status
                for k, v in fields.items():
                    setattr(row, k, v)
                row.updated_at = datetime.now(timezone.utc)
            seen.add(row.id)
            self.signal_misses.pop(row.id, None)
            spec = alert_rules.signal_alert(sig, prev_status)
            if spec:
                spec["data"] = {"signal_id": row.id}
                await raise_alert(db, self.cache, self.s, http=self.http, **spec)
            if row.status in ("SETUP", "CONFIRMED"):
                await paper.open_from_signal(db, row, "auto")
        for row in active:
            if row.id in seen:
                continue
            s = 1 if row.direction == "LONG" else -1
            if price is not None and (price - row.stop_loss) * s <= 0:
                row.active, row.closed_reason = False, "invalidated_stop_crossed"
                continue
            n = self.signal_misses.get(row.id, 0) + 1
            self.signal_misses[row.id] = n
            if n >= MISSES_BEFORE_EXPIRY:
                row.active, row.closed_reason = False, "conditions_no_longer_met"
                self.signal_misses.pop(row.id, None)

    # ------------------------------------------------------------------ paper trading
    async def paper_step(self) -> None:
        ranges, self.price_range = self.price_range, {}
        now = datetime.now(timezone.utc)
        async with dbm.sessionmaker()() as db:
            trades = (await db.execute(select(PaperTrade).where(PaperTrade.status.in_(["pending", "open"])))).scalars().all()
            for t in trades:
                r = ranges.get(t.instrument)
                if r:
                    paper.step(t, r[0], r[1], now)
                elif t.status == "pending" and now >= t.expires_at.replace(tzinfo=t.expires_at.tzinfo or timezone.utc):
                    t.status, t.exit_reason, t.closed_at = "expired", "entry_not_reached", now
            await db.commit()

    # ------------------------------------------------------------------ news
    async def news(self) -> None:
        items, errors = await news_svc.fetch_feeds(self.s.news_feeds, self.http)
        await self.cache.set_json("news:feed_errors", errors, ttl=3600)
        async with dbm.sessionmaker()() as db:
            since = datetime.now(timezone.utc) - timedelta(days=2)
            known = (await db.execute(select(NewsItem).where(NewsItem.published_at >= since))).scalars().all()
            known_hashes = {n.dedup_hash for n in known}
            fresh = [i for i in items if i["dedup_hash"] not in known_hashes and i["published_at"] >= since]
            fresh = news_svc.merge_duplicates(fresh, [n.title for n in known])
            for it in fresh:
                row = NewsItem(
                    **{k: it[k] for k in ("dedup_hash", "source", "url", "title", "summary", "published_at", "assets",
                                          "categories", "sentiment", "importance", "reliability", "is_rumor")},
                    duplicates=it.get("duplicates", []),
                    reaction={"classification_basis": it["classification_basis"]},
                )
                db.add(row)
                if it["importance"] == "high" and it["reliability"] != "low" and not it["is_rumor"] and it["published_at"] >= datetime.now(timezone.utc) - timedelta(hours=2):
                    await raise_alert(
                        db, self.cache, self.s, http=self.http, kind="news", priority="high", instrument=None,
                        title=f"Actualité majeure: {it['source']}", body=it["title"][:180],
                        reason=f"importance haute ({', '.join(it['categories']) or 'mots-clés'}), source {it['reliability']}",
                        dedup_key=f"news:{it['dedup_hash']}", data={"url": it["url"]}, cooldown_minutes=24 * 60,
                    )
            await db.flush()
            await self._news_reactions(db)
            await db.commit()
            recent = (await db.execute(select(NewsItem).where(NewsItem.published_at >= datetime.now(timezone.utc) - timedelta(hours=6)))).scalars().all()
            self.recent_news = [
                {"assets": n.assets, "is_rumor": n.is_rumor, "sentiment": n.sentiment, "importance": n.importance,
                 "reliability": n.reliability, "published_at": n.published_at.replace(tzinfo=n.published_at.tzinfo or timezone.utc)}
                for n in recent
            ]
        if errors and len(errors) == len(self.s.news_feeds):
            raise RuntimeError("all news feeds failed: " + " | ".join(errors[:2]))

    async def _news_reactions(self, db) -> None:
        """Observed price change of the concerned asset 15m / 1h / 4h after publication (primary venue 5m candles)."""
        now = datetime.now(timezone.utc)
        rows = (await db.execute(select(NewsItem).where(NewsItem.published_at >= now - timedelta(hours=24)))).scalars().all()
        for n in rows:
            pub = n.published_at.replace(tzinfo=n.published_at.tzinfo or timezone.utc)
            assets = [a for a in n.assets if a in ("SOL", "BTC", "ETH")] or (["BTC"] if "MACRO" in n.assets else [])
            reaction = dict(n.reaction or {})
            changed = False
            for a in assets:
                inst = next((i for i in self.instruments if i.base == a and i.quote == "USDT"), None)
                c = self.candles.get((inst.key, "5m"))[1] if inst and self.candles.get((inst.key, "5m")) else None
                if not c:
                    continue
                t0 = int(pub.timestamp() * 1000)
                idx0 = next((i for i, t in enumerate(c.time) if t <= t0 < t + 300_000), None)
                if idx0 is None:
                    continue
                r = reaction.setdefault(a, {"price_at_publication": c.open[idx0]})
                for label, mins in (("15m", 15), ("1h", 60), ("4h", 240)):
                    if label in r:
                        continue
                    j = idx0 + mins // 5
                    if j < len(c.close) - 1:  # only closed candles
                        r[label] = round((c.close[j] / r["price_at_publication"] - 1) * 100, 3)
                        changed = True
            if changed:
                n.reaction = reaction

    # ------------------------------------------------------------------ on-chain
    async def onchain_loop(self) -> None:
        data = await onchain.ecosystem(self.http, self.s.defillama_api_url)
        wallets = onchain.parse_wallets(self.s.solana_watch_wallets)
        if wallets:
            cur = await onchain.wallet_balances(self.http, self.s.solana_rpc_url, wallets)
            moves = onchain.balance_moves(self.wallet_balances, cur, wallets, self.s.solana_whale_threshold_sol)
            self.wallet_balances = cur
            data["watched_wallets"] = [{"label": lbl, "address": a, "balance_sol": cur.get(a)} for lbl, a in wallets]
            history = (await self.cache.get_json("onchain:moves")) or []
            history = (moves + history)[:100]
            await self.cache.set_json("onchain:moves", history)
            async with dbm.sessionmaker()() as db:
                for m in moves:
                    await raise_alert(
                        db, self.cache, self.s, http=self.http, kind="whale", priority="medium", instrument="SOL-USDT-PERP",
                        title=f"Mouvement wallet surveillé: {m['wallet']}", body=f"{m['change_sol']:+,.0f} SOL ({m['direction']})",
                        reason=f"variation ≥ {self.s.solana_whale_threshold_sol:,.0f} SOL. {m['note']}",
                        dedup_key=f"whale:{m['address']}:{m['balance_sol']}",
                    )
                await db.commit()
        data["watched_wallets_configured"] = len(wallets)
        await self.cache.set_json("onchain:solana", data, ttl=3600)
        errs = [data[k] for k in ("tvl_error", "dex_error") if k in data]
        if errs:
            raise RuntimeError("DefiLlama: " + " | ".join(errs))

    # ------------------------------------------------------------------ run
    async def run(self) -> None:
        s = self.s
        await asyncio.gather(
            self._every("tickers", s.ticker_interval, self.tickers),
            self._every("orderbook", s.orderbook_interval, self.orderbooks),
            self._every("flows", 5, self.publish_flows),
            self._every("derivatives", s.derivatives_interval, self.derivatives),
            self._every("analysis", s.analysis_interval, self.analysis),
            self._every("paper", 10, self.paper_step),
            self._every("news", s.news_interval, self.news),
            self._every("onchain", s.onchain_interval, self.onchain_loop),
            self.streams(),
        )


async def main() -> None:
    settings = get_settings()
    setup_logging(settings)
    dbm.init_engine(settings.database_url)
    await dbm.create_all()
    cache = RedisCache(settings.redis_url)
    set_cache(cache)
    async with httpx.AsyncClient(timeout=10, headers={"User-Agent": "perp-copilot/1.0"}) as http:
        log.info("worker started: %s (primary venue %s)", settings.watchlist, settings.primary_venue)
        await Worker(settings, cache, http).run()


if __name__ == "__main__":
    asyncio.run(main())
