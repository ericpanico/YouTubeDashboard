import os
import logging
from datetime import datetime
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import isodate
from dotenv import load_dotenv
from ..models.database import SessionLocal
from ..models.models import Channel, Video, VideoSnapshot, ChannelSnapshot
from .quota import execute_youtube_request

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def get_youtube_service():
    api_key = os.getenv('YOUTUBE_API_KEY')
    if not api_key:
        raise ValueError("YOUTUBE_API_KEY not set in environment")
    return build('youtube', 'v3', developerKey=api_key)

def parse_duration(duration_str):
    """Parse ISO 8601 duration to seconds."""
    try:
        return int(isodate.parse_duration(duration_str).total_seconds())
    except:
        return 0

def get_or_create_channel(channel_id, job_run_id=None):
    """Get or create channel in DB."""
    youtube = get_youtube_service()
    session = SessionLocal()
    try:
        channel = session.query(Channel).filter_by(channel_id=channel_id).first()
        if not channel:
            # Fetch channel details
            request = youtube.channels().list(
                part='snippet,statistics',
                id=channel_id
            )
            response = execute_youtube_request(
                request,
                "channels.list",
                job_run_id=job_run_id,
                context="create channel",
            )
            if response['items']:
                item = response['items'][0]
                channel = Channel(
                    channel_id=channel_id,
                    name=item['snippet']['title']
                )
                session.add(channel)
                session.commit()
                logger.info(f"Created channel: {channel.name}")
            else:
                raise ValueError(f"Channel {channel_id} not found")
        return channel
    finally:
        session.close()

def fetch_channel_stats(channel_id, job_run_id=None):
    """Fetch and store channel snapshot."""
    youtube = get_youtube_service()
    session = SessionLocal()
    try:
        request = youtube.channels().list(
            part='statistics',
            id=channel_id
        )
        response = execute_youtube_request(
            request,
            "channels.list",
            job_run_id=job_run_id,
            context="channel statistics",
        )
        if response['items']:
            stats = response['items'][0]['statistics']
            snapshot = ChannelSnapshot(
                channel_id=channel_id,
                subscribers=int(stats.get('subscriberCount', 0)),
                total_views=int(stats.get('viewCount', 0)),
                video_count=int(stats.get('videoCount', 0))
            )
            session.add(snapshot)
            session.commit()
            logger.info(f"Stored channel snapshot for {channel_id}")
    finally:
        session.close()

def fetch_recent_videos(channel_id, job_run_id=None):
    """Fetch recent videos from channel uploads playlist."""
    youtube = get_youtube_service()
    session = SessionLocal()
    try:
        # Get uploads playlist ID
        request = youtube.channels().list(
            part='contentDetails',
            id=channel_id
        )
        response = execute_youtube_request(
            request,
            "channels.list",
            job_run_id=job_run_id,
            context="uploads playlist lookup",
        )
        if not response['items']:
            return
        uploads_playlist_id = response['items'][0]['contentDetails']['relatedPlaylists']['uploads']

        # Get recent videos (last 50)
        request = youtube.playlistItems().list(
            part='snippet',
            playlistId=uploads_playlist_id,
            maxResults=50
        )
        response = execute_youtube_request(
            request,
            "playlistItems.list",
            job_run_id=job_run_id,
            context="recent uploads",
        )

        video_ids = [item['snippet']['resourceId']['videoId'] for item in response['items']]

        if not video_ids:
            return

        # Fetch video details
        request = youtube.videos().list(
            part='snippet,statistics,contentDetails',
            id=','.join(video_ids)
        )
        response = execute_youtube_request(
            request,
            "videos.list",
            job_run_id=job_run_id,
            context="video details and statistics",
        )

        for item in response['items']:
            video_id = item['id']
            snippet = item['snippet']
            stats = item['statistics']
            content_details = item['contentDetails']

            # Check if video exists
            video = session.query(Video).filter_by(video_id=video_id).first()
            if not video:
                video = Video(
                    video_id=video_id,
                    channel_id=channel_id,
                    title=snippet['title'],
                    url=f"https://www.youtube.com/watch?v={video_id}",
                    publish_date=datetime.fromisoformat(snippet['publishedAt'].replace('Z', '+00:00')),
                    duration=parse_duration(content_details['duration']),
                    is_short=content_details.get('duration', '').startswith('PT') and parse_duration(content_details['duration']) < 60
                )
                session.add(video)
                session.commit()
                logger.info(f"Created video: {video.title}")

            # Store snapshot
            snapshot = VideoSnapshot(
                video_id=video_id,
                views=int(stats.get('viewCount', 0)),
                likes=int(stats.get('likeCount', 0)),
                comments=int(stats.get('commentCount', 0))
            )
            session.add(snapshot)
            session.commit()
            logger.info(f"Stored snapshot for video {video_id}")
    finally:
        session.close()

def collect_channel_data(channel_id, job_run_id=None):
    """Main function to collect data for a channel."""
    try:
        logger.info(f"Starting collection for channel {channel_id}")
        get_or_create_channel(channel_id, job_run_id=job_run_id)
        fetch_channel_stats(channel_id, job_run_id=job_run_id)
        fetch_recent_videos(channel_id, job_run_id=job_run_id)
        logger.info(f"Collection completed for channel {channel_id}")
        return True
    except HttpError as e:
        logger.error(f"YouTube API error: {e}")
        return False
    except Exception as e:
        logger.error(f"Error collecting data: {e}")
        return False
