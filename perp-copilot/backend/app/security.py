"""Password hashing, TOTP, JWT access tokens and opaque refresh tokens."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import Settings

_ph = PasswordHasher()  # argon2id with library defaults


def hash_password(password: str) -> str:
    if len(password) < 12:
        raise ValueError("password must be at least 12 characters")
    return _ph.hash(password)


def verify_password(hash_: str, password: str) -> bool:
    try:
        return _ph.verify(hash_, password)
    except (VerificationError, InvalidHashError):
        return False


def new_totp_secret() -> str:
    return pyotp.random_base32()


def verify_totp(secret: str, code: str | None) -> bool:
    if not code:
        return False
    return pyotp.TOTP(secret).verify(code.strip(), valid_window=1)


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh(token: str, settings: Settings) -> str:
    # keyed hash: a DB leak alone does not allow forging/looking up refresh tokens
    return hmac.new(settings.jwt_secret.encode(), token.encode(), hashlib.sha256).hexdigest()


def new_session_id() -> str:
    return str(uuid.uuid4())


def create_access_token(session_id: str, settings: Settings) -> tuple[str, datetime]:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=settings.access_token_minutes)
    token = jwt.encode(
        {"sub": "admin", "sid": session_id, "iat": now, "exp": exp, "iss": settings.jwt_issuer, "typ": "access"},
        settings.jwt_secret,
        algorithm="HS256",
    )
    return token, exp


def decode_access_token(token: str, settings: Settings) -> dict:
    data = jwt.decode(
        token, settings.jwt_secret, algorithms=["HS256"], issuer=settings.jwt_issuer, options={"require": ["exp", "sid"]}
    )
    if data.get("typ") != "access" or data.get("sub") != "admin":
        raise jwt.InvalidTokenError("wrong token type")
    return data
