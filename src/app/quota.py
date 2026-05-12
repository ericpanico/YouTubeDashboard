import logging
from datetime import datetime, time
from typing import Dict, Optional

from sqlalchemy import func

from ..models.database import SessionLocal
from ..models.models import YouTubeApiCallLog

logger = logging.getLogger(__name__)

FREE_DAILY_QUOTA_UNITS = 10000
DAILY_WARNING_THRESHOLD_UNITS = 8000

QUOTA_UNITS = {
    "channels.list": 1,
    "playlistItems.list": 1,
    "videos.list": 1,
    "search.list": 100,
}


def estimated_units_for(call_type: str) -> int:
    return QUOTA_UNITS.get(call_type, 1)


def log_youtube_api_call(
    call_type: str,
    *,
    job_run_id: Optional[int] = None,
    context: Optional[str] = None,
) -> int:
    units = estimated_units_for(call_type)

    if call_type == "search.list":
        logger.warning(
            "YouTube search.list was used for %s. It costs %s quota units per call; avoid it unless channel lookup cannot be done through cheaper endpoints.",
            context or "unspecified context",
            units,
        )

    session = SessionLocal()
    try:
        session.add(
            YouTubeApiCallLog(
                job_run_id=job_run_id,
                call_type=call_type,
                quota_units=units,
                context=context,
            )
        )
        session.commit()
    except Exception:
        logger.exception("Unable to record YouTube quota estimate for %s", call_type)
    finally:
        session.close()

    logger.info(
        "YouTube API call: %s (%s estimated quota unit%s)",
        call_type,
        units,
        "" if units == 1 else "s",
    )
    return units


def execute_youtube_request(
    request,
    call_type: str,
    *,
    job_run_id: Optional[int] = None,
    context: Optional[str] = None,
):
    try:
        return request.execute()
    finally:
        log_youtube_api_call(call_type, job_run_id=job_run_id, context=context)


def get_quota_summary(now: Optional[datetime] = None) -> Dict:
    current = now or datetime.utcnow()
    start = datetime.combine(current.date(), time.min)
    end = datetime.combine(current.date(), time.max)

    session = SessionLocal()
    try:
        rows = (
            session.query(
                YouTubeApiCallLog.call_type,
                func.coalesce(func.sum(YouTubeApiCallLog.quota_units), 0),
                func.count(YouTubeApiCallLog.id),
            )
            .filter(YouTubeApiCallLog.called_at >= start)
            .filter(YouTubeApiCallLog.called_at <= end)
            .group_by(YouTubeApiCallLog.call_type)
            .all()
        )
    finally:
        session.close()

    by_call_type = {
        call_type: {
            "units": int(units or 0),
            "calls": int(calls or 0),
        }
        for call_type, units, calls in rows
    }
    total_units = sum(item["units"] for item in by_call_type.values())

    return {
        "date": current.date().isoformat(),
        "total_units": total_units,
        "free_quota_units": FREE_DAILY_QUOTA_UNITS,
        "warning_threshold_units": DAILY_WARNING_THRESHOLD_UNITS,
        "remaining_free_units": max(FREE_DAILY_QUOTA_UNITS - total_units, 0),
        "warning": total_units >= DAILY_WARNING_THRESHOLD_UNITS,
        "by_call_type": by_call_type,
    }


def get_job_quota_units(job_run_id: int) -> int:
    session = SessionLocal()
    try:
        total = (
            session.query(func.coalesce(func.sum(YouTubeApiCallLog.quota_units), 0))
            .filter(YouTubeApiCallLog.job_run_id == job_run_id)
            .scalar()
        )
        return int(total or 0)
    finally:
        session.close()
