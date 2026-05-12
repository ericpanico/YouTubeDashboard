import pytest
from sqlalchemy import inspect
from ..models.database import engine, Base
from ..models.models import Channel, Video, Transcript, ChannelSnapshot, VideoSnapshot, AlertsLog, JobRun, YouTubeApiCallLog

def test_database_creation():
    """Test that all tables are created."""
    # Create all tables
    Base.metadata.create_all(bind=engine)
    
    # Check tables exist
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    
    expected_tables = [
        "channels", "videos", "transcripts", 
        "channel_snapshots", "video_snapshots",
        "alerts_log", "job_runs", "youtube_api_call_logs"
    ]
    
    for table in expected_tables:
        assert table in tables, f"Table {table} not found"

def test_models_have_correct_columns():
    """Test that models have expected columns."""
    inspector = inspect(engine)
    
    # Check channels table
    columns = [col['name'] for col in inspector.get_columns('channels')]
    assert 'id' in columns
    assert 'channel_id' in columns
    assert 'name' in columns
    
    # Check videos table
    columns = [col['name'] for col in inspector.get_columns('videos')]
    assert 'video_id' in columns
    assert 'channel_id' in columns
    assert 'title' in columns
    
    # Similarly for others, but keep it basic
