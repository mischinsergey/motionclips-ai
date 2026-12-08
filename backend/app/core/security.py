"""Пароли, JWT-токены и утилиты идентификаторов."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import bcrypt
import jwt

from app.core.config import settings

TokenType = Literal[
    "access", "refresh", "email_confirm", "asset_access", "preview_access", "export_access"
]

ALGORITHM = "HS256"


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_uuid() -> str:
    return str(uuid.uuid4())


# --- Пароли ---------------------------------------------------------------


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=settings.auth_bcrypt_rounds)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


# --- Токены ---------------------------------------------------------------


def create_token(
    subject: str,
    token_type: TokenType,
    ttl: timedelta,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    now = utcnow()
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + ttl).timestamp()),
        "jti": new_uuid(),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.app_secret_key, algorithm=ALGORITHM)


def create_access_token(user_id: str, workspace_id: str | None = None) -> str:
    extra = {"ws": workspace_id} if workspace_id else None
    return create_token(
        subject=user_id,
        token_type="access",
        ttl=timedelta(minutes=settings.auth_access_token_ttl_minutes),
        extra_claims=extra,
    )


def create_refresh_token(user_id: str) -> str:
    return create_token(
        subject=user_id,
        token_type="refresh",
        ttl=timedelta(days=settings.auth_refresh_token_ttl_days),
    )


def decode_token(token: str, expected_type: TokenType | None = None) -> dict[str, Any]:
    """Разбирает и проверяет подпись/срок токена.

    Бросает ``jwt.PyJWTError`` — вызывающая сторона переводит это в 401.
    """
    payload = jwt.decode(token, settings.app_secret_key, algorithms=[ALGORITHM])
    if expected_type is not None and payload.get("type") != expected_type:
        raise jwt.InvalidTokenError(f"expected {expected_type} token")
    return payload
