"""Fail RQ jobs that stay queued longer than the SSE queue-wait budget."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from rq.exceptions import NoSuchJobError
from rq.job import Job

from app.core.audit_logger import log_job_terminal
from app.core.config import config
from app.core.logger_setup import CentralizedLogger
from app.database.session import SessionLocal
from app.models.job import Job as DbJob
from app.services.event_outbox import latest_published_event
from app.services.job_events import job_event_bus

logger = CentralizedLogger.get_logger(__name__)

QUEUE_BUSY_MESSAGE = (
    "The analysis queue is busy right now. Please try again in a few minutes."
)

# RQ statuses that mean a worker has not picked the job up yet.
WAITING_RQ_STATUSES = frozenset({"queued", "deferred", "scheduled"})

QueueWaitDecision = Literal["timeout", "wait"]
QueueWaitOutcome = Literal["published", "ignored", "retry"]


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _status_name(status: object) -> str | None:
    if status is None:
        return None
    value = getattr(status, "value", status)
    if isinstance(value, bytes):
        value = value.decode()
    return str(value).lower()


def queue_start_timeout_due(
    rq_status: str | None,
    created_at: datetime,
    *,
    now: datetime | None = None,
    timeout_seconds: int | None = None,
    has_real_event: bool = False,
) -> bool:
    """Return whether a still-queued RQ job has exceeded the queue-wait budget.

    A missing RQ job (production in-process path) and a job a worker has already
    started are not timed out. A real progress event also ends the wait.
    """
    if has_real_event or rq_status is None:
        return False
    if _status_name(rq_status) not in WAITING_RQ_STATUSES:
        return False

    current = _as_utc(now or datetime.now(timezone.utc))
    limit = (
        config.QUEUE_START_TIMEOUT_SECONDS
        if timeout_seconds is None
        else timeout_seconds
    )
    return current - _as_utc(created_at) >= timedelta(seconds=limit)


def queue_wait_decision(
    rq_status: str | None,
    created_at: datetime,
    *,
    now: datetime | None = None,
    timeout_seconds: int | None = None,
    has_real_event: bool = False,
) -> QueueWaitDecision:
    if queue_start_timeout_due(
        rq_status,
        created_at,
        now=now,
        timeout_seconds=timeout_seconds,
        has_real_event=has_real_event,
    ):
        return "timeout"
    return "wait"


def _load_rq_job(job_id: str) -> Job | None:
    from app.queue.redis_client import redis_conn

    try:
        return Job.fetch(str(job_id), connection=redis_conn)
    except NoSuchJobError:
        return None


def _has_real_event(job_id: str) -> bool:
    latest = latest_published_event(job_id)
    if not latest:
        return False
    return latest.get("type") in {"progress", "completed", "failed"}


def _mark_job_failed(job_id: str) -> bool:
    """Mark a still-pending DB job failed. Return False if a worker already claimed it."""
    db = SessionLocal()
    try:
        job = db.query(DbJob).filter(DbJob.id == str(job_id)).first()
        if job is None or job.status != "pending":
            return False
        job.status = "failed"
        job.error_message = QUEUE_BUSY_MESSAGE
        db.commit()
        log_job_terminal(str(job.id), "failed", patient_id=job.patient_id)
        return True
    finally:
        db.close()


def _publish_timeout(job_id: str) -> None:
    job_event_bus.publish(
        str(job_id),
        {
            "type": "failed",
            "job_id": str(job_id),
            "stage": "queued",
            "status": QUEUE_BUSY_MESSAGE,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


def fail_queued_job_if_due(job_id: str, created_at: datetime) -> QueueWaitOutcome:
    """Cancel a still-queued RQ job and publish one failed SSE payload.

    Returns ``published`` when the failed event was handed to the event bus
    (the open subscriber delivers it). ``ignored`` means the wait no longer
    applies. ``retry`` means the job is still queued and a later ping should
    try again.
    """
    if _has_real_event(job_id):
        return "ignored"

    try:
        rq_job = _load_rq_job(job_id)
    except Exception as exc:
        logger.warning("Could not load RQ job %s for queue-wait timeout: %s", job_id, exc)
        return "retry"

    if rq_job is None:
        return "ignored"

    status = _status_name(rq_job.get_status(refresh=True))
    # A previous attempt may have canceled the job and then failed to publish.
    if status == "canceled":
        if not _mark_job_failed(job_id):
            return "ignored"
        _publish_timeout(job_id)
        return "published"

    if queue_wait_decision(status, created_at) != "timeout":
        return "ignored"

    try:
        rq_job.cancel()
        status_after = _status_name(rq_job.get_status(refresh=True))
    except Exception as exc:
        logger.warning("Could not cancel queued job %s: %s", job_id, exc)
        return "retry"

    # Worker dequeued the job between the check and the cancel.
    if status_after == "started" or status_after in WAITING_RQ_STATUSES:
        return "retry" if status_after in WAITING_RQ_STATUSES else "ignored"

    if _has_real_event(job_id):
        return "ignored"

    if not _mark_job_failed(job_id):
        return "ignored"

    _publish_timeout(job_id)
    logger.info("Queue-wait timeout failed job %s before a worker started", job_id)
    return "published"
