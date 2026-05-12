import logging
import threading
from datetime import datetime
from typing import Iterable, Optional

from ..models.database import SessionLocal
from ..models.models import JobRun
from .config import (
    DEFAULT_COLLECTION_INTERVAL_HOURS,
    ConfigError,
    get_collection_interval_hours,
    load_settings,
    parse_channel_ids,
    validate_runtime_config,
)
from .collector import collect_channel_data
from .outliers import detect_outliers
from .transcripts import fetch_missing_transcripts

logger = logging.getLogger(__name__)


def run_collection_job(
    channel_ids: Iterable[str],
    *,
    send_notifications: bool = True,
) -> JobRun:
    """Run one collection cycle and record start/end/status in the database."""
    channels = list(channel_ids)
    session = SessionLocal()
    job = JobRun(job_type="collection_cycle", status="running")
    session.add(job)
    session.commit()
    session.refresh(job)
    job_id = job.id
    session.close()

    logger.info("Starting collection job %s for %s channel(s)", job_id, len(channels))

    try:
        if not channels:
            logger.warning("No YOUTUBE_CHANNEL_IDS configured; collection job will be a no-op")

        failed_channels = []
        for channel_id in channels:
            if not collect_channel_data(channel_id, job_run_id=job_id):
                failed_channels.append(channel_id)

        if failed_channels:
            raise RuntimeError(f"Collection failed for channel(s): {', '.join(failed_channels)}")

        fetch_missing_transcripts()
        settings = load_settings()
        detect_outliers(
            multiplier=settings.outlier_multiplier,
            send_notifications=send_notifications,
        )

        status = "completed"
        error_message = None
        logger.info("Collection job %s completed", job_id)
    except Exception as exc:
        status = "failed"
        error_message = str(exc)
        logger.exception("Collection job %s failed", job_id)

    session = SessionLocal()
    try:
        recorded_job = session.query(JobRun).filter_by(id=job_id).first()
        if recorded_job:
            recorded_job.completed_at = datetime.utcnow()
            recorded_job.status = status
            recorded_job.error_message = error_message
            session.commit()
            session.refresh(recorded_job)
            return recorded_job
    finally:
        session.close()

    job.status = status
    job.completed_at = datetime.utcnow()
    job.error_message = error_message
    return job


class RuntimeScheduler:
    """Small background scheduler for local single-process runtime."""

    def __init__(
        self,
        channel_ids: Iterable[str],
        *,
        interval_hours: float = DEFAULT_COLLECTION_INTERVAL_HOURS,
        send_notifications: bool = True,
        run_on_start: bool = True,
    ):
        self.channel_ids = list(channel_ids)
        self.interval_seconds = interval_hours * 60 * 60
        self.send_notifications = send_notifications
        self.run_on_start = run_on_start
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._run_loop, name="youtube-dashboard-scheduler", daemon=True)
        self._started = False

    def start(self):
        if self._started:
            return
        self._started = True
        self._thread.start()
        logger.info("Runtime scheduler started; interval is %.2f hour(s)", self.interval_seconds / 3600)

    def stop(self):
        self._stop_event.set()
        if self._thread.is_alive():
            self._thread.join(timeout=10)
        logger.info("Runtime scheduler stopped")

    def _run_loop(self):
        if self.run_on_start:
            self._run_once()

        while not self._stop_event.wait(self.interval_seconds):
            self._run_once()

    def _run_once(self):
        run_collection_job(self.channel_ids, send_notifications=self.send_notifications)
