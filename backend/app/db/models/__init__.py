"""Регистрация моделей — импортируется Alembic и тестами."""

from app.db.models.brand_kit import BrandKit
from app.db.models.media import MediaAsset, UploadPart, UploadSession
from app.db.models.project import Project
from app.db.models.user import User
from app.db.models.workspace import Workspace, WorkspaceMember

__all__ = [
    "BrandKit",
    "MediaAsset",
    "Project",
    "UploadPart",
    "UploadSession",
    "User",
    "Workspace",
    "WorkspaceMember",
]
