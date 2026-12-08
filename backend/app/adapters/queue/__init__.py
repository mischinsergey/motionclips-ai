"""Выбор реализации очереди по конфигурации."""

from __future__ import annotations

from functools import lru_cache

from app.adapters.queue.base import JobCancelled, JobError, Queue
from app.adapters.queue.database import DatabaseQueue
from app.core.config import settings


@lru_cache
def get_queue() -> Queue:
    if settings.queue_backend == "redis":
        raise NotImplementedError(
            "Redis queue backend is not implemented yet; use QUEUE_BACKEND=database. "
            "The Queue protocol in app/adapters/queue/base.py is the integration point."
        )
    return DatabaseQueue()  # type: ignore[return-value]


def reset_queue_cache() -> None:
    get_queue.cache_clear()


__all__ = [
    "DatabaseQueue",
    "JobCancelled",
    "JobError",
    "Queue",
    "get_queue",
    "reset_queue_cache",
]
