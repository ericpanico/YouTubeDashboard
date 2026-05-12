from ..app import runtime
from ..models.database import Base, SessionLocal, engine
from ..models.models import JobRun


def test_parse_channel_ids():
    assert runtime.parse_channel_ids(" one, two ,,three ") == ["one", "two", "three"]


def test_normalize_channel_entries_accepts_ids_and_channel_urls():
    from ..app.config import normalize_channel_entries

    assert normalize_channel_entries(
        "UC12345678901234567890\nhttps://www.youtube.com/channel/UCabcdefghijklmnopqrst\n@GoogleDevelopers\nhttps://www.youtube.com/@OpenAI"
    ) == [
        "UC12345678901234567890",
        "https://www.youtube.com/channel/UCabcdefghijklmnopqrst",
        "@GoogleDevelopers",
        "https://www.youtube.com/@OpenAI",
    ]


def test_get_collection_interval_hours_defaults_for_bad_values():
    assert runtime.get_collection_interval_hours("") == 4.0
    assert runtime.get_collection_interval_hours("bad") == 4.0
    assert runtime.get_collection_interval_hours("-1") == 4.0
    assert runtime.get_collection_interval_hours("2.5") == 2.5


def test_validate_runtime_config_reports_missing_values(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "your_youtube_api_key_here")
    monkeypatch.setenv("YOUTUBE_CHANNEL_IDS", "channel_id_1,channel_id_2")

    try:
        runtime.validate_runtime_config(["channel_id_1", "channel_id_2"])
    except runtime.ConfigError as exc:
        message = str(exc)
    else:
        raise AssertionError("Expected ConfigError")

    assert "YOUTUBE_API_KEY" in message
    assert "YOUTUBE_CHANNEL_IDS" in message


def test_validate_runtime_config_accepts_real_values(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "real_key")
    monkeypatch.setenv("YOUTUBE_CHANNEL_IDS", "UC123")

    runtime.validate_runtime_config(["UC123"])


def test_run_collection_job_records_completed_status(monkeypatch):
    Base.metadata.create_all(bind=engine)
    calls = []

    def fake_collect(channel_id, job_run_id=None):
        calls.append(("collect", channel_id))
        return True

    def fake_transcripts():
        calls.append(("transcripts", None))

    def fake_outliers(multiplier, send_notifications):
        calls.append(("outliers", send_notifications))
        return []

    monkeypatch.setattr(runtime, "collect_channel_data", fake_collect)
    monkeypatch.setattr(runtime, "fetch_missing_transcripts", fake_transcripts)
    monkeypatch.setattr(runtime, "detect_outliers", fake_outliers)

    job = runtime.run_collection_job(["chan1", "chan2"], send_notifications=False)

    assert job.status == "completed"
    assert job.completed_at is not None
    assert job.error_message is None
    assert calls == [
        ("collect", "chan1"),
        ("collect", "chan2"),
        ("transcripts", None),
        ("outliers", False),
    ]

    session = SessionLocal()
    try:
        stored_job = session.query(JobRun).filter_by(id=job.id).first()
        assert stored_job.status == "completed"
    finally:
        session.close()


def test_run_collection_job_records_failed_status(monkeypatch):
    Base.metadata.create_all(bind=engine)

    monkeypatch.setattr(runtime, "collect_channel_data", lambda channel_id, job_run_id=None: False)
    monkeypatch.setattr(runtime, "fetch_missing_transcripts", lambda: None)
    monkeypatch.setattr(runtime, "detect_outliers", lambda send_notifications: [])

    job = runtime.run_collection_job(["bad_channel"], send_notifications=True)

    assert job.status == "failed"
    assert job.completed_at is not None
    assert "bad_channel" in job.error_message
