"""Регистрация моделей — импортируется Alembic и тестами."""

from app.db.models.ad import AdBrief, AdConcept, Storyboard, StoryboardScene
from app.db.models.analytics import AnalyticsEvent
from app.db.models.brand_kit import BrandKit
from app.db.models.clip import ClipCandidate
from app.db.models.export import ExportAsset
from app.db.models.job import Job
from app.db.models.media import MediaAsset, UploadPart, UploadSession
from app.db.models.product import Product, ProductAttribute, ProductClaim
from app.db.models.project import Project
from app.db.models.transcript import Transcript, TranscriptSegment, TranscriptWord
from app.db.models.usage import UsageLedger
from app.db.models.user import User
from app.db.models.workspace import Workspace, WorkspaceMember

__all__ = [
    "AdBrief",
    "AnalyticsEvent",
    "AdConcept",
    "BrandKit",
    "ClipCandidate",
    "ExportAsset",
    "Job",
    "MediaAsset",
    "Product",
    "ProductAttribute",
    "ProductClaim",
    "Project",
    "Storyboard",
    "StoryboardScene",
    "Transcript",
    "TranscriptSegment",
    "TranscriptWord",
    "UploadPart",
    "UsageLedger",
    "UploadSession",
    "User",
    "Workspace",
    "WorkspaceMember",
]
