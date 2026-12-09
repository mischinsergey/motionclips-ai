"""HTTP-контракт: аутентификация и профиль."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, SessionDep
from app.schemas.auth import (
    LoginRequest,
    MeOut,
    ReferralOut,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    TokenPair,
    UserOut,
)
from app.services import auth as auth_service
from app.services import referrals

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать аккаунт",
)
def register(payload: RegisterRequest, session: SessionDep) -> RegisterResponse:
    user, confirmation_token = auth_service.register_user(session, payload)
    return RegisterResponse(
        user=UserOut.model_validate(user),
        tokens=auth_service.build_tokens(user),
        email_confirmation_token=confirmation_token,
    )


@router.post("/login", response_model=TokenPair, summary="Вход по email и паролю")
def login(payload: LoginRequest, session: SessionDep) -> TokenPair:
    user = auth_service.authenticate(session, payload.email, payload.password)
    return auth_service.build_tokens(user)


@router.post("/refresh", response_model=TokenPair, summary="Обновить пару токенов")
def refresh(payload: RefreshRequest, session: SessionDep) -> TokenPair:
    return auth_service.refresh_tokens(session, payload.refresh_token)


@router.get("/me", response_model=MeOut, summary="Текущий пользователь и его пространства")
def me(user: CurrentUser, session: SessionDep) -> MeOut:
    return MeOut(
        user=UserOut.model_validate(user),
        workspace_ids=auth_service.list_workspace_ids(session, user),
    )


@router.get("/referral", response_model=ReferralOut, summary="Код и итоги «Пригласи друга»")
def referral(user: CurrentUser, session: SessionDep) -> ReferralOut:
    result = referrals.summary(session, user)
    session.commit()
    return ReferralOut(
        code=result.code,
        invited=result.invited,
        credits_earned=result.credits_earned,
        bonus=result.bonus,
    )


@router.post("/confirm-email", response_model=UserOut, summary="Подтвердить email")
def confirm_email(payload: dict, session: SessionDep) -> UserOut:
    token = str(payload.get("token", ""))
    return UserOut.model_validate(auth_service.confirm_email(session, token))


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Выход (клиент удаляет токены)",
)
def logout() -> Response:
    # Токены подписанные и короткоживущие; отзыв списком реализуется вместе с командной версией.
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Закрыть аккаунт",
)
def close_account(user: CurrentUser, session: SessionDep) -> Response:
    auth_service.close_account(session, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
