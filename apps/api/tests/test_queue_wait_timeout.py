from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

from app.services.queue_wait_timeout import (
    fail_queued_job_if_due,
    queue_wait_decision,
)

NOW = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)


def test_queued_job_past_deadline_times_out():
    created_at = NOW - timedelta(seconds=121)
    assert (
        queue_wait_decision("queued", created_at, now=NOW, timeout_seconds=120)
        == "timeout"
    )


def test_started_job_does_not_time_out():
    created_at = NOW - timedelta(seconds=121)
    assert (
        queue_wait_decision("started", created_at, now=NOW, timeout_seconds=120)
        == "wait"
    )


def test_queued_job_before_deadline_waits():
    created_at = NOW - timedelta(seconds=30)
    assert (
        queue_wait_decision("queued", created_at, now=NOW, timeout_seconds=120)
        == "wait"
    )


def test_missing_rq_job_does_not_time_out():
    created_at = NOW - timedelta(seconds=121)
    assert (
        queue_wait_decision(None, created_at, now=NOW, timeout_seconds=120) == "wait"
    )


def test_real_progress_event_ends_the_wait():
    created_at = NOW - timedelta(seconds=121)
    assert (
        queue_wait_decision(
            "queued",
            created_at,
            now=NOW,
            timeout_seconds=120,
            has_real_event=True,
        )
        == "wait"
    )


def test_cancel_race_when_worker_starts_does_not_publish(mocker):
    rq_job = MagicMock()
    rq_job.get_status.side_effect = ["queued", "started"]
    mocker.patch(
        "app.services.queue_wait_timeout._load_rq_job",
        return_value=rq_job,
    )
    mocker.patch("app.services.queue_wait_timeout._has_real_event", return_value=False)
    mark = mocker.patch("app.services.queue_wait_timeout._mark_job_failed")
    publish = mocker.patch("app.services.queue_wait_timeout._publish_timeout")

    outcome = fail_queued_job_if_due("job-1", NOW - timedelta(seconds=121))

    assert outcome == "ignored"
    rq_job.cancel.assert_called_once()
    mark.assert_not_called()
    publish.assert_not_called()


def test_still_queued_job_is_canceled_and_published(mocker):
    rq_job = MagicMock()
    rq_job.get_status.side_effect = ["queued", "canceled"]
    mocker.patch(
        "app.services.queue_wait_timeout._load_rq_job",
        return_value=rq_job,
    )
    mocker.patch("app.services.queue_wait_timeout._has_real_event", return_value=False)
    mark = mocker.patch(
        "app.services.queue_wait_timeout._mark_job_failed",
        return_value=True,
    )
    publish = mocker.patch("app.services.queue_wait_timeout._publish_timeout")

    outcome = fail_queued_job_if_due("job-1", NOW - timedelta(seconds=121))

    assert outcome == "published"
    rq_job.cancel.assert_called_once()
    mark.assert_called_once_with("job-1")
    publish.assert_called_once_with("job-1")


def test_missing_rq_job_is_ignored(mocker):
    mocker.patch("app.services.queue_wait_timeout._load_rq_job", return_value=None)
    mocker.patch("app.services.queue_wait_timeout._has_real_event", return_value=False)

    outcome = fail_queued_job_if_due("job-1", NOW - timedelta(seconds=121))

    assert outcome == "ignored"
