"""Учёт расхода кредитов (ТЗ §11.3, §13 UsageLedger).

Правило §11.3: сначала оценить расход и зарезервировать, затем выполнить операцию,
списать фактическое и вернуть остаток при неудаче. Здесь это реализовано в одном месте:
резерв при постановке задания, списание при успехе, возврат при провале.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDPrimaryKeyMixin, utcnow

LEDGER_RESERVED = "reserved"
LEDGER_CHARGED = "charged"
LEDGER_REFUNDED = "refunded"
LEDGER_FAILED = "failed"


class UsageLedger(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "usage_ledger"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    project_id: Mapped[str | None] = mapped_column(String(36), index=True)
    job_id: Mapped[str | None] = mapped_column(String(36), index=True)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    units: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    credits_reserved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    credits_charged: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=LEDGER_RESERVED, nullable=False)
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


__all__ = [
    "LEDGER_CHARGED",
    "LEDGER_FAILED",
    "LEDGER_REFUNDED",
    "LEDGER_RESERVED",
    "UsageLedger",
]
