"""FastAPI-зависимости: текущий пользователь и типы для аннотаций."""

from __future__ import annotations

from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.adapters.media import MediaProbe, get_media_probe
from app.adapters.storage import Storage, get_storage
from app.core.errors import UnauthorizedError
from app.core.security import decode_token
from app.db.models.user import User
from app.db.session import get_session

bearer_scheme = HTTPBearer(auto_error=False)

ACCESS_DENIED = "Your session is no longer valid. Please sign in again."


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: Annotated[Session, Depends(get_session)],
) -> User:
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError()
    try:
        payload = decode_token(credentials.credentials, expected_type="access")
    except jwt.PyJWTError as exc:  # истёк или подделан
        raise UnauthorizedError(ACCESS_DENIED) from exc
    user_id = payload.get("sub")
    if not user_id:
        raise UnauthorizedError(ACCESS_DENIED)
    user = session.get(User, user_id)
    if user is None or user.account_status == "closed":
        raise UnauthorizedError(ACCESS_DENIED)
    return user


SessionDep = Annotated[Session, Depends(get_session)]
CurrentUser = Annotated[User, Depends(get_current_user)]
StorageDep = Annotated[Storage, Depends(get_storage)]
MediaProbeDep = Annotated[MediaProbe, Depends(get_media_probe)]
