"""Alerts: de-duplication, cooldown, priority and discreet Expo push notifications."""
from __future__ import annotations

import logging
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import Cache
from app.config import Settings
from app.models import Alert, AuthSession, PushDevice

log = logging.getLogger(__name__)

PRIORITY_PUSH = {"high", "medium"}


async def raise_alert(
    db: AsyncSession,
    cache: Cache,
    settings: Settings,
    *,
    kind: str,
    priority: str,
    title: str,
    body: str,
    reason: str,
    dedup_key: str,
    instrument: str | None = None,
    data: dict[str, Any] | None = None,
    cooldown_minutes: int | None = None,
    http: httpx.AsyncClient | None = None,
) -> Alert | None:
    """Store an alert unless the same dedup_key fired during the cooldown. Push if priority >= medium."""
    ttl = 60 * (cooldown_minutes if cooldown_minutes is not None else settings.alert_cooldown_minutes)
    if not await cache.set_if_absent(f"alert-cd:{dedup_key}", ttl):
        return None
    alert = Alert(
        kind=kind, priority=priority, title=title, body=body, reason=reason,
        dedup_key=dedup_key, instrument=instrument, data=data or {},
    )
    db.add(alert)
    await db.flush()
    if priority in PRIORITY_PUSH and http is not None:
        alert.pushed = await send_push(db, settings, http, alert)
    await cache.publish("live", {"type": "alert", "id": alert.id, "kind": kind, "priority": priority})
    return alert


def lock_screen_text(alert: Alert, discreet: bool) -> tuple[str, str]:
    """Discreet mode: no asset, price, direction or amount on the lock screen."""
    if discreet:
        return "Copilot", {"high": "Nouvelle alerte prioritaire", "medium": "Nouvelle alerte"}.get(alert.priority, "Nouvelle alerte")
    return alert.title, alert.body


async def send_push(db: AsyncSession, settings: Settings, http: httpx.AsyncClient, alert: Alert) -> bool:
    rows = (
        await db.execute(
            select(PushDevice.expo_token).join(AuthSession, AuthSession.id == PushDevice.session_id).where(AuthSession.revoked.is_(False))
        )
    ).scalars().all()
    if not rows:
        return False
    title, body = lock_screen_text(alert, settings.push_discreet)
    msgs = [
        {
            "to": tok,
            "title": title,
            "body": body,
            "sound": "default" if alert.priority == "high" else None,
            "priority": "high" if alert.priority == "high" else "normal",
            "data": {"alertId": alert.id},  # only an id: details are fetched by the app after unlock
        }
        for tok in rows
    ]
    headers = {"Content-Type": "application/json"}
    if settings.expo_access_token:
        headers["Authorization"] = f"Bearer {settings.expo_access_token}"
    try:
        r = await http.post(settings.expo_push_url, json=msgs, headers=headers, timeout=15)
        r.raise_for_status()
        return True
    except Exception as e:
        log.warning("push failed: %s", e)
        return False
