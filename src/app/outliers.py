import logging
from datetime import datetime, timedelta
from typing import List, Tuple
import os
from ..models.database import SessionLocal
from ..models.models import Video, VideoSnapshot, AlertsLog, Channel
from ..utils.notifications import send_outlier_alert

logger = logging.getLogger(__name__)

def calculate_velocity(snapshots: List[VideoSnapshot]) -> float:
    """Calculate view velocity (views per hour) from snapshots."""
    if len(snapshots) < 2:
        return 0.0
    
    # Sort by date
    snapshots.sort(key=lambda s: s.snapshot_date)
    
    earliest = snapshots[0]
    latest = snapshots[-1]
    
    time_diff = latest.snapshot_date - earliest.snapshot_date
    if time_diff.total_seconds() == 0:
        return 0.0
    
    view_diff = latest.views - earliest.views
    hours = time_diff.total_seconds() / 3600
    
    return view_diff / hours if hours > 0 else 0.0

def get_channel_baseline_velocity(channel_id: str, days: int = 7, exclude_video_id: str = None) -> float:
    """Calculate baseline velocity for a channel from recent videos."""
    session = SessionLocal()
    try:
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        
        # Get videos from the channel published in the last N days
        videos = session.query(Video).filter(
            Video.channel_id == channel_id,
            Video.publish_date >= cutoff_date
        ).all()
        if exclude_video_id:
            videos = [video for video in videos if video.video_id != exclude_video_id]
        
        velocities = []
        for video in videos:
            snapshots = session.query(VideoSnapshot).filter(
                VideoSnapshot.video_id == video.video_id
            ).order_by(VideoSnapshot.snapshot_date).all()
            
            if len(snapshots) >= 2:
                vel = calculate_velocity(snapshots)
                if vel > 0:  # Only positive velocities
                    velocities.append(vel)
        
        if not velocities:
            return 0.0
        
        # Return average velocity
        return sum(velocities) / len(velocities)
    finally:
        session.close()

def detect_outliers(multiplier: float = 3.0, dry_run: bool = False, send_notifications: bool = False) -> List[Tuple[str, float, float]]:
    """Detect outlier videos and optionally log alerts and send notifications."""
    session = SessionLocal()
    try:
        cutoff_date = datetime.utcnow() - timedelta(hours=48)
        
        # Get videos published in last 48 hours
        recent_videos = session.query(Video).filter(
            Video.publish_date >= cutoff_date
        ).all()
        
        outliers = []
        
        for video in recent_videos:
            # Get snapshots for this video
            snapshots = session.query(VideoSnapshot).filter(
                VideoSnapshot.video_id == video.video_id
            ).order_by(VideoSnapshot.snapshot_date).all()
            
            if len(snapshots) < 2:
                continue
            
            current_velocity = calculate_velocity(snapshots)
            
            # Get channel baseline
            baseline = get_channel_baseline_velocity(video.channel_id, exclude_video_id=video.video_id)
            
            if baseline == 0:
                continue
            
            threshold = baseline * multiplier
            
            if current_velocity > threshold:
                # Check for existing alert
                existing_alert = session.query(AlertsLog).filter(
                    AlertsLog.video_id == video.video_id,
                    AlertsLog.alert_type == 'high_velocity'
                ).first()
                
                if existing_alert:
                    logger.info(f"Skipping duplicate alert for {video.video_id}")
                    continue
                
                outliers.append((video.video_id, current_velocity, baseline))
                
                if not dry_run:
                    alert = AlertsLog(
                        video_id=video.video_id,
                        alert_type='high_velocity',
                        message=f'high_velocity: {current_velocity:.1f} views/hr (baseline: {baseline:.1f})'
                    )
                    session.add(alert)
                    session.commit()
                    logger.info(f"Logged alert for {video.video_id}")
                    
                    if send_notifications:
                        # Get channel name and latest views
                        channel = session.query(Channel).filter_by(channel_id=video.channel_id).first()
                        latest_snapshot = session.query(VideoSnapshot).filter_by(video_id=video.video_id).order_by(VideoSnapshot.snapshot_date.desc()).first()
                        
                        if channel and latest_snapshot:
                            ratio = current_velocity / baseline if baseline > 0 else 0
                            success = send_outlier_alert(
                                video_id=video.video_id,
                                channel_name=channel.name,
                                video_title=video.title,
                                current_views=latest_snapshot.views,
                                ratio=ratio,
                                youtube_url=video.url
                            )
                            if success:
                                logger.info(f"Notification sent for {video.video_id}")
                            else:
                                logger.error(f"Failed to send notification for {video.video_id}")
                else:
                    logger.info(f"Dry run: Would alert for {video.video_id} (velocity: {current_velocity:.1f}, baseline: {baseline:.1f})")
        
        return outliers
    finally:
        session.close()
