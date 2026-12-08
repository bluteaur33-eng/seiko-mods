"""Single-admin authentication. There is NO registration endpoint: the admin is created with the CLI."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import get_cache
from app.config import Settings, get_settings
from app.db import get_session
from app.deps import client_ip, require_admin
from app.models import AdminUser, AuditLog, AuthSession, PushDevice
from app.security import (
    create_access_token,
    hash_refresh,
    new_refresh_token,
    new_session_id,
    verify_password,
    verify_totp,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)
    totp: str | None = Field(default=None, max_length=10)
    device_name: str = Field(default="mobile", max_length=128)


class RefreshIn(BaseModel):
    refresh_token: str = Field(max_length=200)


class TokenOut(BaseModel):
    access_token: str
    access_expires_at: datetime
    refresh_token: str
    session_id: str


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(d: datetime | None) -> datetime | None:
    return d.replace(tzinfo=d.tzinfo or timezone.utc) if d else None


async def _issue(db: AsyncSession, settings: Settings, sess: AuthSession) -> TokenOut:
    refresh = new_refresh_token()
    sess.refresh_hash = hash_refresh(refresh, settings)
    sess.last_used_at = _now()
    access, exp = create_access_token(sess.id, settings)
    await db.commit()
    return TokenOut(access_token=access, access_expires_at=exp, refresh_token=refresh, session_id=sess.id)


@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, request: Request, db: AsyncSession = Depends(get_session), settings: Settings = Depends(get_settings)):
    ip = client_ip(request)
    cache = get_cache()
    # per-IP throttle (in addition to the account lockout below)
    if await cache.incr(f"login-ip:{ip}", 900) > 20:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too many attempts")
    admin = (await db.execute(select(AdminUser))).scalar_one_or_none()
    generic = HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid credentials")
    if admin is None:
        raise generic
    if admin.locked_until and _aware(admin.locked_until) > _now():
        raise HTTPException(status.HTTP_423_LOCKED, "account temporarily locked")
    ok = body.username == admin.username and verify_password(admin.password_hash, body.password)
    if ok and admin.totp_secret:
        ok = verify_totp(admin.totp_secret, body.totp)
    if not ok:
        admin.failed_logins += 1
        if admin.failed_logins >= settings.login_max_attempts:
            admin.locked_until = _now() + timedelta(minutes=settings.login_lockout_minutes)
            admin.failed_logins = 0
        db.add(AuditLog(event="login_failed", detail=body.username[:64], ip=ip))
        await db.commit()
        raise generic
    admin.failed_logins = 0
    admin.locked_until = None
    sess = AuthSession(
        id=new_session_id(),
        refresh_hash="",
        device_name=body.device_name,
        ip=ip,
        expires_at=_now() + timedelta(days=settings.refresh_token_days),
    )
    db.add(sess)
    db.add(AuditLog(event="login_ok", detail=body.device_name, ip=ip))
    await db.flush()
    return await _issue(db, settings, sess)


@router.post("/refresh", response_model=TokenOut)
async def refresh(body: RefreshIn, request: Request, db: AsyncSession = Depends(get_session), settings: Settings = Depends(get_settings)):
    h = hash_refresh(body.refresh_token, settings)
    sess = (await db.execute(select(AuthSession).where(AuthSession.refresh_hash == h))).scalar_one_or_none()
    now = _now()
    if (
        sess is None
        or sess.revoked
        or _aware(sess.expires_at) < now
        or _aware(sess.last_used_at) < now - timedelta(days=settings.session_idle_days)
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session invalid")
    sess.ip = client_ip(request)
    return await _issue(db, settings, sess)  # rotation: the old refresh token is now useless


@router.post("/logout")
async def logout(sess: AuthSession = Depends(require_admin), db: AsyncSession = Depends(get_session)):
    s = await db.get(AuthSession, sess.id)
    s.revoked = True
    await db.commit()
    return {"ok": True}


@router.get("/sessions")
async def sessions(cur: AuthSession = Depends(require_admin), db: AsyncSession = Depends(get_session)):
    rows = (await db.execute(select(AuthSession).where(AuthSession.revoked.is_(False)).order_by(AuthSession.last_used_at.desc()))).scalars().all()
    return [
        {"id": s.id, "device_name": s.device_name, "ip": s.ip, "created_at": s.created_at, "last_used_at": s.last_used_at, "current": s.id == cur.id}
        for s in rows
    ]


@router.delete("/sessions/{session_id}")
async def revoke(session_id: str, cur: AuthSession = Depends(require_admin), db: AsyncSession = Depends(get_session)):
    s = await db.get(AuthSession, session_id)
    if s is None:
        raise HTTPException(404)
    s.revoked = True
    db.add(AuditLog(event="session_revoked", detail=session_id))
    await db.commit()
    return {"ok": True}


@router.post("/sessions/revoke-others")
async def revoke_others(cur: AuthSession = Depends(require_admin), db: AsyncSession = Depends(get_session)):
    await db.execute(update(AuthSession).where(AuthSession.id != cur.id).values(revoked=True))
    db.add(AuditLog(event="sessions_revoked_all_others"))
    await db.commit()
    return {"ok": True}


class DeviceIn(BaseModel):
    expo_token: str = Field(max_length=255, pattern=r"^(ExponentPushToken|ExpoPushToken)\[[A-Za-z0-9_\-]+\]$")


@router.post("/push-device")
async def register_device(body: DeviceIn, cur: AuthSession = Depends(require_admin), db: AsyncSession = Depends(get_session)):
    existing = (await db.execute(select(PushDevice).where(PushDevice.expo_token == body.expo_token))).scalar_one_or_none()
    if existing:
        existing.session_id = cur.id
    else:
        db.add(PushDevice(session_id=cur.id, expo_token=body.expo_token))
    await db.commit()
    return {"ok": True}
