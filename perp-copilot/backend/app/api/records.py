"""Signals, alerts, news, risk calculator and paper trading endpoints."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_admin
from app.models import Alert, NewsItem, PaperAccount, PaperTrade, Signal
from app.services import paper
from app.services.risk import RiskInput, compute

router = APIRouter(prefix="/api", tags=["records"], dependencies=[Depends(require_admin)])


def _signal(s: Signal) -> dict:
    return {
        "id": s.id, "instrument": s.instrument, "venue": s.venue, "direction": s.direction, "status": s.status,
        "strategy": s.strategy, "timeframe": s.timeframe, "entry_low": s.entry_low, "entry_high": s.entry_high,
        "stop_loss": s.stop_loss, "take_profits": s.take_profits, "risk_reward": s.risk_reward, "score": s.score,
        "active": s.active, "closed_reason": s.closed_reason, "created_at": s.created_at, "updated_at": s.updated_at,
        "detail": s.payload,
    }


@router.get("/signals")
async def list_signals(
    active: bool = True, instrument: str | None = None, limit: int = Query(50, le=200), db: AsyncSession = Depends(get_session)
):
    q = select(Signal).order_by(Signal.updated_at.desc()).limit(limit)
    if active:
        q = q.where(Signal.active.is_(True))
    if instrument:
        q = q.where(Signal.instrument == instrument.upper())
    return [_signal(s) for s in (await db.execute(q)).scalars().all()]


@router.get("/signals/{signal_id}")
async def get_signal(signal_id: int, db: AsyncSession = Depends(get_session)):
    s = await db.get(Signal, signal_id)
    if not s:
        raise HTTPException(404)
    return _signal(s)


@router.get("/alerts")
async def list_alerts(limit: int = Query(100, le=300), unread: bool = False, db: AsyncSession = Depends(get_session)):
    q = select(Alert).order_by(Alert.created_at.desc()).limit(limit)
    if unread:
        q = q.where(Alert.read.is_(False))
    rows = (await db.execute(q)).scalars().all()
    return [
        {"id": a.id, "kind": a.kind, "instrument": a.instrument, "priority": a.priority, "title": a.title, "body": a.body,
         "reason": a.reason, "data": a.data, "read": a.read, "created_at": a.created_at}
        for a in rows
    ]


@router.post("/alerts/read-all")
async def read_all(db: AsyncSession = Depends(get_session)):
    await db.execute(update(Alert).values(read=True))
    await db.commit()
    return {"ok": True}


@router.get("/news")
async def list_news(
    asset: str | None = None, hours: int = Query(48, le=24 * 14), importance: str | None = None, db: AsyncSession = Depends(get_session)
):
    q = select(NewsItem).where(NewsItem.published_at >= datetime.now(timezone.utc) - timedelta(hours=hours)).order_by(NewsItem.published_at.desc()).limit(200)
    if importance:
        q = q.where(NewsItem.importance == importance)
    rows = (await db.execute(q)).scalars().all()
    if asset:
        rows = [n for n in rows if asset.upper() in n.assets]
    return [
        {"id": n.id, "source": n.source, "url": n.url, "title": n.title, "summary": n.summary, "published_at": n.published_at,
         "assets": n.assets, "categories": n.categories, "sentiment": n.sentiment, "importance": n.importance,
         "reliability": n.reliability, "is_rumor": n.is_rumor, "duplicates": n.duplicates, "reaction": n.reaction}
        for n in rows
    ]


@router.post("/risk/calculate")
async def risk_calc(body: RiskInput):
    return compute(body)


# ----------------------------------------------------------------------------- paper trading
class PaperIn(BaseModel):
    instrument: str = Field(max_length=32)
    direction: Literal["long", "short"]
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    take_profits: list[float] = Field(min_length=1, max_length=3)
    quantity: float | None = Field(default=None, gt=0)
    expiry_hours: float = Field(default=24, gt=0, le=24 * 14)


class PaperFromSignal(BaseModel):
    signal_id: int


class AccountIn(BaseModel):
    initial_capital: float = Field(gt=0)
    risk_per_trade_pct: float = Field(gt=0, le=10)


def _trade(t: PaperTrade) -> dict:
    return {k: getattr(t, k) for k in (
        "id", "source", "signal_id", "instrument", "direction", "strategy", "timeframe", "status", "entry_price", "fill_price",
        "stop_loss", "take_profits", "tp_hit", "quantity", "remaining_qty", "realized_pnl", "fees_paid", "expires_at",
        "opened_at", "closed_at", "exit_reason", "created_at")} | {"simulated": True}


@router.get("/paper/{source}/trades")
async def paper_trades(source: Literal["manual", "auto"], db: AsyncSession = Depends(get_session)):
    rows = (await db.execute(select(PaperTrade).where(PaperTrade.source == source).order_by(PaperTrade.created_at.desc()).limit(200))).scalars().all()
    return [_trade(t) for t in rows]


@router.get("/paper/{source}/stats")
async def paper_stats(source: Literal["manual", "auto"], db: AsyncSession = Depends(get_session)):
    acc = await paper.get_account(db, source)
    st = await paper.statistics(db, source)
    await db.commit()
    return st | {"initial_capital": acc.initial_capital, "equity": round(acc.initial_capital + st["net_pnl"], 2), "risk_per_trade_pct": acc.risk_per_trade_pct}


@router.put("/paper/{source}/account")
async def paper_account(source: Literal["manual", "auto"], body: AccountIn, db: AsyncSession = Depends(get_session)):
    acc: PaperAccount = await paper.get_account(db, source)
    acc.initial_capital, acc.risk_per_trade_pct = body.initial_capital, body.risk_per_trade_pct
    await db.commit()
    return {"ok": True}


@router.post("/paper/manual/trades")
async def paper_open(body: PaperIn, db: AsyncSession = Depends(get_session)):
    try:
        t = await paper.open_trade(
            db, source="manual", instrument=body.instrument.upper(), direction=body.direction, entry=body.entry,
            stop=body.stop, take_profits=body.take_profits, quantity=body.quantity, expiry_hours=body.expiry_hours,
        )
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    await db.commit()
    return _trade(t)


@router.post("/paper/manual/from-signal")
async def paper_from_signal(body: PaperFromSignal, db: AsyncSession = Depends(get_session)):
    sig = await db.get(Signal, body.signal_id)
    if not sig:
        raise HTTPException(404)
    t = await paper.open_from_signal(db, sig, "manual")
    if t is None:
        raise HTTPException(409, "already tracked")
    await db.commit()
    return _trade(t)


@router.post("/paper/manual/trades/{trade_id}/cancel")
async def paper_cancel(trade_id: int, db: AsyncSession = Depends(get_session)):
    t = await db.get(PaperTrade, trade_id)
    if not t or t.source != "manual":
        raise HTTPException(404)
    if t.status != "pending":
        raise HTTPException(409, "only pending simulated trades can be cancelled (open ones end at stop / targets)")
    t.status, t.exit_reason, t.closed_at = "cancelled", "user", datetime.now(timezone.utc)
    await db.commit()
    return _trade(t)
