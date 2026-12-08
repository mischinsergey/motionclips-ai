"""Worker: забирает задания из очереди и выполняет обработчики.

Запускается отдельным процессом (ТЗ §17.2: масштабирование worker независимо от web):

    python -m app.worker            # бесконечный цикл
    python -m app.worker --once     # обработать одно задание и выйти (удобно в тестах)
"""

from __future__ import annotations

import logging
import os
import socket
import time
import uuid
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.adapters.media import get_media_probe
from app.adapters.queue import JobCancelled, get_queue
from app.adapters.storage import get_storage
from app.core.config import settings
from app.core.logging import configure_logging
from app.db.session import SessionLocal
from app.services import usage as usage_service
from app.worker.handlers import JobContext, describe_failure, get_handler

logger = logging.getLogger(__name__)


def new_worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:6]}"


def _process(session: Session, job, worker_id: str, queue) -> bool:
    handler = get_handler(job.task_type)
    if handler is None:
        logger.error("no handler for task type %s (job %s)", job.task_type, job.id)
        queue.fail(
            session,
            job,
            "unknown_task",
            "This task type is not supported by the current worker.",
            internal=f"registered tasks: {', '.join(sorted(_registered()))}",
            # Повтор не поможет: такого обработчика нет и не появится.
            retryable=False,
        )
        return True

    context = JobContext(
        job=job,
        session=session,
        queue=queue,
        storage=get_storage(),
        probe=get_media_probe(),
    )
    logger.info("job %s (%s) started by %s", job.id, job.task_type, worker_id)
    try:
        result = handler(context) or {}
    except JobCancelled:
        logger.info("job %s cancelled", job.id)
        return True
    except BaseException as exc:  # noqa: BLE001 - любая ошибка не должна ронять worker
        code, user_message, internal, retryable = describe_failure(exc)
        logger.warning("job %s failed: %s", job.id, code, exc_info=True)
        queue.fail(session, job, code, user_message, internal=internal, retryable=retryable)
        session.refresh(job)
        if job.status in {"failed", "cancelled"}:
            # Операция не выполнена — резерв возвращается на баланс (ТЗ §11.3).
            usage_service.refund(session, usage_service.find_reservation(session, job.id))
        return True

    queue.complete(session, job, result)
    usage_service.charge(session, usage_service.find_reservation(session, job.id))
    logger.info("job %s finished", job.id)
    return True


def _registered() -> list[str]:
    from app.worker.handlers import registered_tasks

    return registered_tasks()


def run_once(worker_id: str | None = None) -> bool:
    """Обрабатывает не более одного задания. True, если задание было."""
    worker_id = worker_id or new_worker_id()
    queue = get_queue()
    session = SessionLocal()
    try:
        job = queue.claim(session, worker_id)
        if job is None:
            return False
        return _process(session, job, worker_id, queue)
    finally:
        session.close()


def run_forever(
    *,
    worker_id: str | None = None,
    max_jobs: int | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> int:
    worker_id = worker_id or new_worker_id()
    logger.info(
        "worker %s started (queue=%s, probe=%s)",
        worker_id,
        settings.queue_backend,
        settings.media_probe_provider,
    )
    processed = 0
    idle_rounds = 0
    session = SessionLocal()
    try:
        get_queue().requeue_stale(session, settings.job_lock_timeout_minutes)
    finally:
        session.close()

    while True:
        if should_stop is not None and should_stop():
            break
        if run_once(worker_id):
            processed += 1
            idle_rounds = 0
            if max_jobs is not None and processed >= max_jobs:
                break
            continue
        idle_rounds += 1
        if idle_rounds == 120:
            # Раз в минуту при простое возвращаем в очередь зависшие задания.
            session = SessionLocal()
            try:
                requeued = get_queue().requeue_stale(session, settings.job_lock_timeout_minutes)
                if requeued:
                    logger.warning("requeued %s stalled jobs", requeued)
            finally:
                session.close()
            idle_rounds = 0
        time.sleep(settings.job_poll_seconds)
    logger.info("worker %s stopped after %s jobs", worker_id, processed)
    return processed


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="python -m app.worker")
    parser.add_argument("--once", action="store_true", help="process at most one job and exit")
    parser.add_argument("--max-jobs", type=int, default=None, help="stop after N jobs")
    args = parser.parse_args(argv)

    configure_logging("DEBUG" if settings.app_debug else "INFO")
    if args.once:
        processed = 1 if run_once() else 0
        print(f"processed={processed}")
        return 0
    run_forever(max_jobs=args.max_jobs)
    return 0
