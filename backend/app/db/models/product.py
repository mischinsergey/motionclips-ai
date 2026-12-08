"""Product Ad Studio: товар, атрибуты и утверждения (ТЗ §6.1, §6.2, §13)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

# Статусы утверждений из ТЗ §6.2 / §13.
CLAIM_UNSUPPORTED = "unsupported"
CLAIM_USER_CONFIRMED = "user_confirmed"
CLAIM_CONFIRMED = "confirmed"
CLAIM_REJECTED = "rejected"
VALID_CLAIM_STATUSES = {
    CLAIM_UNSUPPORTED,
    CLAIM_USER_CONFIRMED,
    CLAIM_CONFIRMED,
    CLAIM_REJECTED,
}

#: Утверждения с этими статусами можно использовать в рекламном сценарии.
USABLE_CLAIM_STATUSES = {CLAIM_USER_CONFIRMED, CLAIM_CONFIRMED}

ATTRIBUTE_UNVERIFIED = "unverified"
ATTRIBUTE_VERIFIED = "verified"


class Product(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "products"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(160))
    category: Mapped[str | None] = mapped_column(String(120))
    target_market: Mapped[str | None] = mapped_column(String(64))
    language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # Оригинальные изображения товара: используются как защищённый слой, без деформации.
    image_asset_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    price: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(8))

    def __repr__(self) -> str:
        return f"<Product {self.id} {self.name!r}>"


class ProductAttribute(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "product_attributes"

    product_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("products.id", ondelete="CASCADE"), index=True, nullable=False
    )
    attribute_name: Mapped[str] = mapped_column(String(120), nullable=False)
    attribute_value: Mapped[str] = mapped_column(String(400), nullable=False)
    # manual | extracted | url
    source_type: Mapped[str] = mapped_column(String(16), default="manual", nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(400))
    status: Mapped[str] = mapped_column(String(16), default=ATTRIBUTE_UNVERIFIED, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProductClaim(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "product_claims"

    product_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("products.id", ondelete="CASCADE"), index=True, nullable=False
    )
    claim_text: Mapped[str] = mapped_column(String(600), nullable=False)
    # feature | benefit | compatibility | warranty | offer | certification
    claim_type: Mapped[str] = mapped_column(String(32), default="feature", nullable=False)
    supporting_attribute_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    evidence_reference: Mapped[str | None] = mapped_column(String(600))
    status: Mapped[str] = mapped_column(String(16), default=CLAIM_UNSUPPORTED, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now().astimezone()
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(Text)


__all__: list[Any] = [
    "ATTRIBUTE_UNVERIFIED",
    "ATTRIBUTE_VERIFIED",
    "CLAIM_CONFIRMED",
    "CLAIM_REJECTED",
    "CLAIM_UNSUPPORTED",
    "CLAIM_USER_CONFIRMED",
    "Product",
    "ProductAttribute",
    "ProductClaim",
    "USABLE_CLAIM_STATUSES",
    "VALID_CLAIM_STATUSES",
]
