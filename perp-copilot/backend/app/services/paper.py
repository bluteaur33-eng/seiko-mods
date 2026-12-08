"""Paper trading: simulated positions evaluated against live mark prices. No order is ever sent."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PaperAccount, PaperTrade, Signal

DEFAULT_SPLIT = [0.5, 0.3, 0.2]


async def get_account(db: AsyncSession, source: str) -> PaperAccount:
    acc = (await db.execute(select(PaperAccount).where(PaperAccount.source == source))).scalar_one_or_none()
    if acc is None:
        acc = PaperAccount(source=source, initial_capital=10_000.0, risk_per_trade_pct=1.0)
        db.add(acc)
        await db.flush()
    return acc


def _split(n: int) -> list[float]:
    if n <= 0:
        return []
    base = DEFAULT_SPLIT[:n]
    tot = sum(base)
    return [x / tot for x in base]


async def open_trade(
    db: AsyncSession,
    *,
    source: str,
    instrument: str,
    direction: str,
    entry: float,
    stop: float,
    take_profits: list[float],
    strategy: str = "manual",
    timeframe: str = "-",
    signal_id: int | None = None,
    expiry_hours: float = 12,
    quantity: float | None = None,
) -> PaperTrade:
    direction = direction.lower()
    s = 1 if direction == "long" else -1
    if (entry - stop) * s <= 0:
        raise ValueError("stop must be on the losing side of the entry")
    acc = await get_account(db, source)
    if quantity is None:
        stats = await statistics(db, source)
        equity = acc.initial_capital + stats["net_pnl"]
        quantity = equity * acc.risk_per_trade_pct / 100 / abs(entry - stop)
    tps = sorted(take_profits, key=lambda x: x * s)
    t = PaperTrade(
        source=source,
        signal_id=signal_id,
        instrument=instrument,
        direction=direction,
        strategy=strategy,
        timeframe=timeframe,
        status="pending",
        entry_price=entry,
        stop_loss=stop,
        take_profits=tps,
        tp_split=_split(len(tps)) or [1.0],
        tp_hit=[False] * len(tps),
        quantity=quantity,
        remaining_qty=quantity,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=expiry_hours),
    )
    db.add(t)
    await db.flush()
    return t


async def open_from_signal(db: AsyncSession, sig: Signal, source: str = "auto") -> PaperTrade | None:
    existing = (await db.execute(select(PaperTrade).where(PaperTrade.signal_id == sig.id, PaperTrade.source == source))).first()
    if existing:
        return None
    return await open_trade(
        db,
        source=source,
        instrument=sig.instrument,
        direction=sig.direction,
        entry=(sig.entry_low + sig.entry_high) / 2,
        stop=sig.stop_loss,
        take_profits=list(sig.take_profits),
        strategy=sig.strategy,
        timeframe=sig.timeframe,
        signal_id=sig.id,
    )


def _close_part(t: PaperTrade, qty: float, price: float) -> None:
    s = 1 if t.direction == "long" else -1
    assert t.fill_price is not None
    t.realized_pnl += s * (price - t.fill_price) * qty
    fee = t.fee_rate * price * qty
    t.fees_paid += fee
    t.realized_pnl -= fee
    t.remaining_qty -= qty


def step(t: PaperTrade, high: float, low: float, now: datetime) -> None:
    """Advance a trade with the price range observed since the last step (conservative: stop first)."""
    s = 1 if t.direction == "long" else -1
    if t.status == "pending":
        if now >= t.expires_at.replace(tzinfo=t.expires_at.tzinfo or timezone.utc):
            t.status, t.exit_reason, t.closed_at = "expired", "entry_not_reached", now
            return
        if low <= t.entry_price <= high:
            t.status, t.fill_price, t.opened_at = "open", t.entry_price, now
            t.fees_paid += t.fee_rate * t.entry_price * t.quantity
            t.realized_pnl -= t.fee_rate * t.entry_price * t.quantity
        else:
            return
    if t.status != "open":
        return
    stop_hit = (low <= t.stop_loss) if s > 0 else (high >= t.stop_loss)
    if stop_hit:  # worst case assumption when stop and TP are inside the same range
        _close_part(t, t.remaining_qty, t.stop_loss)
        t.status, t.exit_reason, t.closed_at = "closed", "stop_loss" if not any(t.tp_hit) else "stop_after_tp", now
        return
    hits = list(t.tp_hit)
    for i, tp in enumerate(t.take_profits):
        if hits[i]:
            continue
        if (high >= tp) if s > 0 else (low <= tp):
            qty = t.quantity * t.tp_split[i] if i < len(t.take_profits) - 1 else t.remaining_qty
            _close_part(t, min(qty, t.remaining_qty), tp)
            hits[i] = True
    t.tp_hit = hits
    if t.remaining_qty <= 1e-12 or all(hits):
        t.status, t.exit_reason, t.closed_at = "closed", "take_profit", now


async def statistics(db: AsyncSession, source: str) -> dict[str, Any]:
    rows = (
        await db.execute(select(PaperTrade).where(PaperTrade.source == source).order_by(PaperTrade.closed_at))
    ).scalars().all()
    closed = [t for t in rows if t.status == "closed"]
    pnl = [t.realized_pnl for t in closed]
    wins = [p for p in pnl if p > 0]
    losses = [p for p in pnl if p <= 0]
    equity, peak, mdd = 0.0, 0.0, 0.0
    for p in pnl:
        equity += p
        peak = max(peak, equity)
        mdd = max(mdd, peak - equity)

    def group(key: str) -> dict[str, dict]:
        g: dict[str, list[float]] = defaultdict(list)
        for t in closed:
            g[getattr(t, key)].append(t.realized_pnl)
        return {
            k: {"trades": len(v), "win_rate": round(sum(1 for x in v if x > 0) / len(v) * 100, 1), "net_pnl": round(sum(v), 2)}
            for k, v in g.items()
        }

    return {
        "source": source,
        "simulated": True,
        "trades_closed": len(closed),
        "trades_open": sum(1 for t in rows if t.status == "open"),
        "trades_pending": sum(1 for t in rows if t.status == "pending"),
        "win_rate": round(len(wins) / len(closed) * 100, 1) if closed else None,
        "profit_factor": round(sum(wins) / abs(sum(losses)), 2) if losses and sum(losses) != 0 else None,
        "net_pnl": round(sum(pnl), 2),
        "max_drawdown": round(mdd, 2),
        "by_timeframe": group("timeframe"),
        "by_strategy": group("strategy"),
    }
