"""Кредиты: оценка, резерв, списание и возврат (ТЗ §11.3, §11.4)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError
from app.core.security import utcnow
from app.db.models.usage import (
    LEDGER_CHARGED,
    LEDGER_FAILED,
    LEDGER_REFUNDED,
    LEDGER_RESERVED,
    UsageLedger,
)
from app.db.models.workspace import Workspace

#: Сколько кредитов стоит операция. Значения — данные, а не константы в коде логики:
#: тарифы утверждаются после измерения себестоимости (ТЗ §11.4).
OPERATION_COSTS: dict[str, int] = {
    "media.transcribe": 10,
    "clip.analyze": 6,
    "clip.preview_render": 4,
    "clip.render_export": 12,
    "product.extract_facts": 3,
    "ad.render": 15,
    "uploads.cleanup_expired": 0,
    "media.probe_asset": 0,
}


#: Сколько токенов покрывает один кредит для LLM-операций.
TOKENS_PER_CREDIT = 1000
#: Минимум кредитов за вызов модели, даже если ответ короткий.
MIN_TOKENS_CREDITS = 1


def credits_for_tokens(total_tokens: int) -> int:
    """Токены в кредиты: один кредит за каждую 1000 токенов, минимум один."""
    if total_tokens <= 0:
        return 0
    return max(MIN_TOKENS_CREDITS, -(-total_tokens // TOKENS_PER_CREDIT))


def estimate_credits(task_type: str, units: int = 1) -> int:
    base = OPERATION_COSTS.get(task_type, 1)
    return max(0, base) * max(1, units)


def _total_reserved(session: Session, workspace_id: str) -> int:
    return (
        session.scalar(
            select(func.coalesce(func.sum(UsageLedger.credits_reserved), 0)).where(
                UsageLedger.workspace_id == workspace_id,
                UsageLedger.status == LEDGER_RESERVED,
            )
        )
        or 0
    )


def available_credits(session: Session, workspace: Workspace) -> int:
    """Баланс минус уже зарезервированное под незавершённые задания."""
    return max(0, workspace.credit_balance - _total_reserved(session, workspace.id))


def reserve(
    session: Session,
    *,
    workspace: Workspace,
    task_type: str,
    project_id: str | None = None,
    job_id: str | None = None,
    units: int = 1,
    meta: dict[str, Any] | None = None,
) -> UsageLedger | None:
    """Резервирует кредиты до запуска операции. Бесплатные операции не журналируются."""
    credits = estimate_credits(task_type, units)
    if credits <= 0:
        return None

    if available_credits(session, workspace) < credits:
        raise AppError(
            code="insufficient_credits",
            message=(
                "Not enough credits for this operation. "
                f"It needs {credits}, available {available_credits(session, workspace)}."
            ),
            status_code=402,
            details={"required": credits, "available": available_credits(session, workspace)},
        )

    entry = UsageLedger(
        workspace_id=workspace.id,
        project_id=project_id,
        job_id=job_id,
        operation=task_type,
        units=max(1, units),
        credits_reserved=credits,
        credits_charged=0,
        status=LEDGER_RESERVED,
        meta=meta or {},
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry


def charge(session: Session, entry: UsageLedger | None, *, actual: int | None = None) -> None:
    """Списывает фактический расход; разница резерва возвращается на баланс."""
    if entry is None or entry.status != LEDGER_RESERVED:
        return
    workspace = session.get(Workspace, entry.workspace_id)
    charged = entry.credits_reserved if actual is None else max(0, actual)
    if workspace is not None:
        workspace.credit_balance = max(
            0,
            workspace.credit_balance - entry.credits_reserved + (entry.credits_reserved - charged),
        )
    entry.credits_charged = charged
    entry.status = LEDGER_CHARGED
    entry.settled_at = utcnow()
    session.commit()


def refund(session: Session, entry: UsageLedger | None, *, reason: str = "job_failed") -> None:
    """Возвращает резерв целиком: операция не выполнена."""
    if entry is None or entry.status != LEDGER_RESERVED:
        return
    entry.status = LEDGER_REFUNDED if reason == "job_failed" else LEDGER_FAILED
    entry.credits_charged = 0
    entry.meta = {**(entry.meta or {}), "refund_reason": reason}
    entry.settled_at = utcnow()
    session.commit()


def find_reservation(session: Session, job_id: str) -> UsageLedger | None:
    return session.scalar(
        select(UsageLedger)
        .where(UsageLedger.job_id == job_id, UsageLedger.status == LEDGER_RESERVED)
        .order_by(UsageLedger.created_at.desc())
        .limit(1)
    )


def settle_job(session: Session, job) -> None:
    """Закрывает резерв задания: по токенам, если провайдер их вернул, иначе по оценке.

    Один общий путь для всех операций: обработчик лишь кладёт `tokens` в результат,
    а списание считает биллинг, а не сам обработчик (ТЗ §11.3).
    """
    entry = find_reservation(session, job.id)
    if entry is None:
        return
    tokens = int((job.result_json or {}).get("tokens") or 0)
    if tokens > 0:
        charge(session, entry, actual=credits_for_tokens(tokens))
    else:
        charge(session, entry)


def workspace_usage(session: Session, workspace: Workspace) -> dict[str, Any]:
    rows = list(
        session.scalars(
            select(UsageLedger)
            .where(UsageLedger.workspace_id == workspace.id)
            .order_by(UsageLedger.created_at.desc())
            .limit(50)
        )
    )
    charged = (
        session.scalar(
            select(func.coalesce(func.sum(UsageLedger.credits_charged), 0)).where(
                UsageLedger.workspace_id == workspace.id,
                UsageLedger.status == LEDGER_CHARGED,
            )
        )
        or 0
    )
    by_operation: dict[str, int] = {}
    for row in rows:
        if row.status == LEDGER_CHARGED:
            by_operation[row.operation] = by_operation.get(row.operation, 0) + row.credits_charged
    return {
        "balance": workspace.credit_balance,
        "available": available_credits(session, workspace),
        "reserved": _total_reserved(session, workspace.id),
        "charged_total": charged,
        "by_operation": by_operation,
        "recent": [
            {
                "id": row.id,
                "operation": row.operation,
                "status": row.status,
                "reserved": row.credits_reserved,
                "charged": row.credits_charged,
                "project_id": row.project_id,
                "job_id": row.job_id,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ],
        "limits": {
            "upload_max_duration_minutes": settings.upload_max_duration_minutes,
            "preview_height": settings.preview_height,
            "export_height": settings.export_height,
        },
    }
