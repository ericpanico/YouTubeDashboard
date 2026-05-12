from sqlalchemy import Column, Integer, String, DateTime, Text, Boolean, Float, ForeignKey
from sqlalchemy.orm import relationship
from .database import Base
import datetime

class Channel(Base):
    __tablename__ = "channels"

    id = Column(Integer, primary_key=True, index=True)
    channel_id = Column(String, unique=True, index=True)
    name = Column(String)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

class Video(Base):
    __tablename__ = "videos"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(String, unique=True, index=True)
    channel_id = Column(String, ForeignKey("channels.channel_id"))
    title = Column(String)
    url = Column(String)
    publish_date = Column(DateTime)
    duration = Column(Integer)  # in seconds
    is_short = Column(Boolean)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    channel = relationship("Channel")

class Transcript(Base):
    __tablename__ = "transcripts"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(String, ForeignKey("videos.video_id"))
    transcript_text = Column(Text)
    source_type = Column(String)  # e.g., 'youtube', 'manual'
    language = Column(String, nullable=True)
    word_count = Column(Integer, nullable=True)
    pulled_at = Column(DateTime, default=datetime.datetime.utcnow)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    video = relationship("Video")

class ChannelSnapshot(Base):
    __tablename__ = "channel_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    channel_id = Column(String, ForeignKey("channels.channel_id"))
    subscribers = Column(Integer)
    total_views = Column(Integer)
    video_count = Column(Integer)
    snapshot_date = Column(DateTime, default=datetime.datetime.utcnow)

    channel = relationship("Channel")

class VideoSnapshot(Base):
    __tablename__ = "video_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(String, ForeignKey("videos.video_id"))
    views = Column(Integer)
    likes = Column(Integer)
    comments = Column(Integer)
    snapshot_date = Column(DateTime, default=datetime.datetime.utcnow)

    video = relationship("Video")

class AlertsLog(Base):
    __tablename__ = "alerts_log"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(String, ForeignKey("videos.video_id"))
    alert_type = Column(String)  # e.g., 'high_velocity'
    message = Column(String)
    sent_at = Column(DateTime, default=datetime.datetime.utcnow)

    video = relationship("Video")

class JobRun(Base):
    __tablename__ = "job_runs"

    id = Column(Integer, primary_key=True, index=True)
    job_type = Column(String)  # e.g., 'data_collection'
    started_at = Column(DateTime, default=datetime.datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    status = Column(String)  # 'running', 'completed', 'failed'
    error_message = Column(Text, nullable=True)


class YouTubeApiCallLog(Base):
    __tablename__ = "youtube_api_call_logs"

    id = Column(Integer, primary_key=True, index=True)
    job_run_id = Column(Integer, ForeignKey("job_runs.id"), nullable=True, index=True)
    call_type = Column(String, index=True)
    quota_units = Column(Integer)
    context = Column(String, nullable=True)
    called_at = Column(DateTime, default=datetime.datetime.utcnow, index=True)

    job_run = relationship("JobRun")
