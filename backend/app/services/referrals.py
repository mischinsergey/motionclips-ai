"""Программа «Пригласи друга».

У каждого пользователя есть короткий код. Ссылка вида `/register?ref=КОД` передаёт код
при регистрации; новый пользователь и пригласивший получают бонусные кредиты на своё
основное рабочее пространство. Бонус начисляется один раз, за регистрацию нового аккаунта.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models.user import User
from app.db.models.workspace import Workspace

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8


@dataclass(frozen=True, slots=True)
class ReferralSummary:
    code: str
    invited: int
    credits_earned: int
    bonus: int


def _new_code() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(CODE_LENGTH))


def ensure_code(session: Session, user: User) -> str:
    """Код пользователя; создаётся при первом обращении."""
    if user.referral_code:
        return user.referral_code
    for _ in range(10):
        code = _new_code()
        if session.scalar(select(User.id).where(User.referral_code == code)) is None:
            user.referral_code = code
            session.flush()
            return code
    raise RuntimeError("could not allocate a referral code")  # pragma: no cover


def find_referrer(session: Session, code: str | None) -> User | None:
    cleaned = (code or "").strip().upper()
    if not cleaned or len(cleaned) > 32:
        return None
    return session.scalar(select(User).where(User.referral_code == cleaned))


def _main_workspace(session: Session, user: User) -> Workspace | None:
    return session.scalar(
        select(Workspace)
        .where(Workspace.owner_user_id == user.id)
        .order_by(Workspace.created_at)
        .limit(1)
    )


def apply_referral(session: Session, *, new_user: User, workspace: Workspace, code: str | None):
    """Привязывает нового пользователя к пригласившему и начисляет бонус обоим."""
    referrer = find_referrer(session, code)
    if referrer is None or referrer.id == new_user.id or referrer.account_status == "closed":
        return None
    bonus = settings.referral_bonus_credits
    new_user.referred_by_id = referrer.id
    workspace.credit_balance += bonus
    referrer_workspace = _main_workspace(session, referrer)
    if referrer_workspace is not None:
        referrer_workspace.credit_balance += bonus
    return referrer


def summary(session: Session, user: User) -> ReferralSummary:
    code = ensure_code(session, user)
    invited = session.scalar(
        select(func.count()).select_from(User).where(User.referred_by_id == user.id)
    )
    bonus = settings.referral_bonus_credits
    return ReferralSummary(
        code=code, invited=int(invited or 0), credits_earned=int(invited or 0) * bonus, bonus=bonus
    )


__all__ = ["ReferralSummary", "apply_referral", "ensure_code", "find_referrer", "summary"]
