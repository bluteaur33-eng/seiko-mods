from __future__ import annotations

from datetime import datetime, timezone

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db import get_session
from app.models import AuthSession
from app.security import decode_access_token

bearer = HTTPBearer(auto_error=False)


async def require_admin(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> AuthSession:
    """Every protected route: valid access JWT AND a live, non-revoked session row."""
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing token")
    try:
        data = decode_access_token(creds.credentials, settings)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from None
    sess = await db.get(AuthSession, data["sid"])
    now = datetime.now(timezone.utc)
    if sess is None or sess.revoked or sess.expires_at.replace(tzinfo=sess.expires_at.tzinfo or timezone.utc) < now:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session revoked or expired")
    return sess


def client_ip(request: Request) -> str | None:
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else None)
