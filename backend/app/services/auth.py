"""Регистрация, вход, токены, подтверждение email (ТЗ §4.1)."""

from __future__ import annotations

import logging
from datetime import timedelta

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ConflictError, ForbiddenError, UnauthorizedError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    create_token,
    decode_token,
    hash_password,
    utcnow,
    verify_password,
)
from app.db.models.user import User
from app.db.models.workspace import WorkspaceMember
from app.schemas.auth import RegisterRequest, TokenPair
from app.services import referrals
from app.services.brand_kits import ensure_default_brand_kit
from app.services.workspaces import create_workspace

logger = logging.getLogger(__name__)

INVALID_CREDENTIALS = "Incorrect email or password."
EMAIL_CONFIRM_TTL = timedelta(hours=24)


def _token_pair(user: User) -> TokenPair:
    return TokenPair(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
        expires_in=settings.auth_access_token_ttl_minutes * 60,
    )


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_user_by_email(session: Session, email: str) -> User | None:
    return session.scalar(select(User).where(User.email == normalize_email(email)))


def register_user(session: Session, payload: RegisterRequest) -> tuple[User, str | None]:
    email = normalize_email(payload.email)
    if get_user_by_email(session, email) is not None:
        raise ConflictError("An account with this email already exists.", code="email_taken")

    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        display_name=(payload.display_name or "").strip() or None,
        locale=payload.locale or "en",
        account_status="active",
    )
    session.add(user)
    session.flush()

    workspace = create_workspace(
        session, user, name=f"{(payload.display_name or email.split('@')[0]).strip()}'s workspace"
    )
    ensure_default_brand_kit(session, user, workspace.id)
    referrals.ensure_code(session, user)
    referrals.apply_referral(
        session, new_user=user, workspace=workspace, code=payload.referral_code
    )

    confirmation_token: str | None = None
    if settings.auth_email_confirmation_required:
        user.account_status = "pending_email"
        confirmation_token = create_token(
            subject=user.id, token_type="email_confirm", ttl=EMAIL_CONFIRM_TTL
        )
        # Заглушка почтового провайдера: письмо не отправляется, токен пишем в журнал.
        logger.info("email confirmation token for %s: %s", user.email, confirmation_token)

    session.commit()
    session.refresh(user)
    return user, confirmation_token


def authenticate(session: Session, email: str, password: str) -> User:
    user = get_user_by_email(session, email)
    if user is None or not verify_password(password, user.password_hash):
        raise UnauthorizedError(INVALID_CREDENTIALS)
    if user.account_status == "closed":
        raise ForbiddenError("This account has been closed.")
    if user.account_status == "pending_email":
        raise ForbiddenError("Please confirm your email address to continue.")
    user.last_login_at = utcnow()
    session.commit()
    return user


def build_tokens(user: User) -> TokenPair:
    return _token_pair(user)


def refresh_tokens(session: Session, refresh_token: str) -> TokenPair:
    try:
        payload = decode_token(refresh_token, expected_type="refresh")
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Your session has expired. Please sign in again.") from exc
    user = session.get(User, payload.get("sub", ""))
    if user is None or user.account_status != "active":
        raise UnauthorizedError("Your session is no longer valid. Please sign in again.")
    return _token_pair(user)


def confirm_email(session: Session, token: str) -> User:
    try:
        payload = decode_token(token, expected_type="email_confirm")
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("This confirmation link is invalid or has expired.") from exc
    user = session.get(User, payload.get("sub", ""))
    if user is None:
        raise UnauthorizedError("This confirmation link is invalid or has expired.")
    if user.email_confirmed_at is None:
        user.email_confirmed_at = utcnow()
        user.account_status = "active"
        session.commit()
        session.refresh(user)
    return user


def list_workspace_ids(session: Session, user: User) -> list[str]:
    stmt = select(WorkspaceMember.workspace_id).where(WorkspaceMember.user_id == user.id)
    return list(session.scalars(stmt))


def close_account(session: Session, user: User) -> None:
    """Закрытие аккаунта (ТЗ §4.1). Файлы удаляются отдельной задачей хранения."""
    user.account_status = "closed"
    user.display_name = None
    session.commit()
