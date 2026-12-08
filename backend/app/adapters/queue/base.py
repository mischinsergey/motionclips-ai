"""Интерфейс очереди фоновых заданий.

Состояние задания хранится в БД (ТЗ §17.1), очередь отвечает только за выбор задания,
отчёт о прогрессе и переходы статусов. Реализация по умолчанию — на самой БД: так
разработка и тесты не требуют Redis, а интерфейс позволяет добавить Redis/брокер позже.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from sqlalchemy.orm import Session

from app.db.models.job import Job


class JobCancelled(Exception):
    """Пользователь отменил задание; обработчик должен остановиться."""


class JobError(Exception):
    """Ожидаемая ошибка обработчика: пользователю — безопасный текст."""

    def __init__(
        self,
        code: str,
        user_message: str,
        internal: str | None = None,
        retryable: bool = True,
    ) -> None:
        super().__init__(user_message)
        self.code = code
        self.user_message = user_message
        self.internal = internal
        #: Есть ли смысл повторять задание (например, сбой провайдера — да,
        #: а «в файле нет аудио» — нет, содержимое не изменится).
        self.retryable = retryable


@runtime_checkable
class Queue(Protocol):
    name: str

    def claim(self, session: Session, worker_id: str) -> Job | None:
        """Атомарно забирает следующее доступное задание и помечает его running."""
        ...

    def report_progress(
        self, session: Session, job: Job, percent: int, message: str | None = None
    ) -> None: ...

    def complete(self, session: Session, job: Job, result: dict[str, Any]) -> Job: ...

    def fail(
        self,
        session: Session,
        job: Job,
        code: str,
        user_message: str,
        internal: str | None = None,
        retryable: bool = True,
    ) -> Job: ...

    def requeue_stale(self, session: Session, older_than_minutes: int) -> int:
        """Возвращает в очередь задания, зависшие в running дольше лимита."""
        ...
