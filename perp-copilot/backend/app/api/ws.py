"""Authenticated WebSocket relaying live events (ticks, new analysis, alerts)."""
from __future__ import annotations

import asyncio
import contextlib
from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.cache import CH_LIVE, get_cache
from app.config import get_settings
from app.db import sessionmaker
from app.models import AuthSession
from app.security import decode_access_token

router = APIRouter()


@router.websocket("/ws/live")
async def live(ws: WebSocket):
    """The first message must be {"token": "<access token>"} (never put the token in the URL: it ends up in logs)."""
    await ws.accept()
    settings = get_settings()
    try:
        first = await asyncio.wait_for(ws.receive_json(), timeout=10)
        data = decode_access_token(str(first.get("token", "")), settings)
        async with sessionmaker()() as db:
            sess = await db.get(AuthSession, data["sid"])
            if sess is None or sess.revoked or sess.expires_at.replace(tzinfo=sess.expires_at.tzinfo or timezone.utc) < datetime.now(timezone.utc):
                raise jwt.InvalidTokenError("session")
    except (asyncio.TimeoutError, jwt.PyJWTError, ValueError, KeyError):
        await ws.close(code=4401)
        return
    await ws.send_json({"type": "hello"})
    exp = data["exp"]

    async def pump():
        async for msg in get_cache().subscribe(CH_LIVE):
            if datetime.now(timezone.utc).timestamp() > exp:
                await ws.close(code=4401)  # client reconnects with a fresh access token
                return
            await ws.send_json(msg)

    task = asyncio.create_task(pump())
    try:
        while True:
            await ws.receive_text()  # keep-alive / detect disconnect
    except WebSocketDisconnect:
        pass
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task
