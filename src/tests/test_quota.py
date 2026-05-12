from datetime import datetime

from ..app.quota import (
    DAILY_WARNING_THRESHOLD_UNITS,
    execute_youtube_request,
    get_job_quota_units,
    get_quota_summary,
    log_youtube_api_call,
)
from ..models.database import SessionLocal
from ..models.models import JobRun, YouTubeApiCallLog


class DummyRequest:
    def __init__(self, response=None):
        self.response = response or {"ok": True}

    def execute(self):
        return self.response


def test_log_youtube_api_call_records_estimated_units():
    units = log_youtube_api_call("videos.list", context="test")

    assert units == 1

    session = SessionLocal()
    try:
        log = session.query(YouTubeApiCallLog).one()
        assert log.call_type == "videos.list"
        assert log.quota_units == 1
        assert log.context == "test"
    finally:
        session.close()


def test_execute_youtube_request_logs_after_execute():
    response = execute_youtube_request(DummyRequest({"items": []}), "channels.list")

    assert response == {"items": []}

    summary = get_quota_summary()
    assert summary["total_units"] == 1
    assert summary["by_call_type"]["channels.list"]["calls"] == 1


def test_job_quota_units_are_summed():
    session = SessionLocal()
    try:
        job = JobRun(job_type="test", status="running")
        other_job = JobRun(job_type="test", status="running")
        session.add_all([job, other_job])
        session.commit()
        job_id = job.id
        other_job_id = other_job.id
    finally:
        session.close()

    log_youtube_api_call("channels.list", job_run_id=job_id)
    log_youtube_api_call("playlistItems.list", job_run_id=job_id)
    log_youtube_api_call("videos.list", job_run_id=other_job_id)

    assert get_job_quota_units(job_id) == 2


def test_quota_summary_warns_above_threshold():
    session = SessionLocal()
    try:
        session.add(
            YouTubeApiCallLog(
                call_type="videos.list",
                quota_units=DAILY_WARNING_THRESHOLD_UNITS,
                context="test warning",
            )
        )
        session.commit()
    finally:
        session.close()

    summary = get_quota_summary(now=datetime.utcnow())

    assert summary["total_units"] >= DAILY_WARNING_THRESHOLD_UNITS
    assert summary["warning"] is True
