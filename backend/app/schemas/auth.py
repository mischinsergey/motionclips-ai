"""Схемы аутентификации и профиля."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import EmailStr, Field, StringConstraints

from app.schemas.base import APIModel

Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]


class RegisterRequest(APIModel):
    email: EmailStr
    password: Password
    display_name: Annotated[str | None, StringConstraints(max_length=120)] = None
    locale: Annotated[str, StringConstraints(max_length=8)] = "en"
    #: Код пригласившего из ссылки /register?ref=КОД.
    referral_code: Annotated[str | None, StringConstraints(max_length=32)] = None


class LoginRequest(APIModel):
    email: EmailStr
    password: str


class RefreshRequest(APIModel):
    refresh_token: str


class TokenPair(APIModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(APIModel):
    id: str
    email: EmailStr
    display_name: str | None
    locale: str
    account_status: str
    email_confirmed_at: datetime | None
    created_at: datetime


class RegisterResponse(APIModel):
    user: UserOut
    tokens: TokenPair
    # В dev-режиме вместо письма возвращаем токен подтверждения (см. §4.1).
    email_confirmation_token: str | None = Field(default=None)


class ReferralOut(APIModel):
    code: str
    invited: int
    credits_earned: int
    bonus: int


class MeOut(APIModel):
    user: UserOut
    workspace_ids: list[str]
