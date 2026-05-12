import pytest
from datetime import datetime, timedelta
from ..app.outliers import calculate_velocity, get_channel_baseline_velocity, detect_outliers
from ..models.database import SessionLocal
from ..models.models import Video, VideoSnapshot, Channel, AlertsLog

def test_calculate_velocity():
    # Create fake snapshots
    base_time = datetime.utcnow()
    snapshots = [
        VideoSnapshot(snapshot_date=base_time, views=100),
        VideoSnapshot(snapshot_date=base_time + timedelta(hours=1), views=200),
        VideoSnapshot(snapshot_date=base_time + timedelta(hours=2), views=300),
    ]
    
    velocity = calculate_velocity(snapshots)
    assert velocity == 100.0  # (300-100) / 2 hours

def test_calculate_velocity_single_snapshot():
    snapshots = [VideoSnapshot(snapshot_date=datetime.utcnow(), views=100)]
    velocity = calculate_velocity(snapshots)
    assert velocity == 0.0

def test_get_channel_baseline_velocity():
    session = SessionLocal()
    
    # Create test channel
    channel = Channel(channel_id='test_chan', name='Test Channel')
    session.add(channel)
    
    # Create test videos with snapshots
    base_time = datetime.utcnow() - timedelta(days=3)
    
    video1 = Video(
        video_id='vid1',
        channel_id='test_chan',
        title='Vid1',
        url='url1',
        publish_date=base_time,
        duration=100,
        is_short=False
    )
    session.add(video1)
    
    # Snapshots for vid1: 100 views over 2 hours = 50 views/hr
    session.add(VideoSnapshot(video_id='vid1', snapshot_date=base_time, views=0))
    session.add(VideoSnapshot(video_id='vid1', snapshot_date=base_time + timedelta(hours=2), views=100))
    
    video2 = Video(
        video_id='vid2',
        channel_id='test_chan',
        title='Vid2',
        url='url2',
        publish_date=base_time,
        duration=100,
        is_short=False
    )
    session.add(video2)
    
    # Snapshots for vid2: 200 views over 2 hours = 100 views/hr
    session.add(VideoSnapshot(video_id='vid2', snapshot_date=base_time, views=0))
    session.add(VideoSnapshot(video_id='vid2', snapshot_date=base_time + timedelta(hours=2), views=200))
    
    session.commit()
    session.close()
    
    baseline = get_channel_baseline_velocity('test_chan', days=7)
    assert baseline == 75.0  # Average of 50 and 100

def test_detect_outliers():
    session = SessionLocal()
    
    # Create test channel
    channel = Channel(channel_id='test_chan', name='Test Channel')
    session.add(channel)
    
    # Create baseline videos (older)
    base_time = datetime.utcnow() - timedelta(days=3)
    
    baseline_video = Video(
        video_id='baseline_vid',
        channel_id='test_chan',
        title='Baseline',
        url='url',
        publish_date=base_time,
        duration=100,
        is_short=False
    )
    session.add(baseline_video)
    
    # Baseline: 50 views/hr
    session.add(VideoSnapshot(video_id='baseline_vid', snapshot_date=base_time, views=0))
    session.add(VideoSnapshot(video_id='baseline_vid', snapshot_date=base_time + timedelta(hours=2), views=100))
    
    # Create recent video (within 48 hours)
    recent_time = datetime.utcnow() - timedelta(hours=24)
    outlier_video = Video(
        video_id='outlier_vid',
        channel_id='test_chan',
        title='Outlier',
        url='url2',
        publish_date=recent_time,
        duration=100,
        is_short=False
    )
    session.add(outlier_video)
    
    # Outlier: 300 views/hr (above 50 * 3 = 150 threshold)
    session.add(VideoSnapshot(video_id='outlier_vid', snapshot_date=recent_time, views=0))
    session.add(VideoSnapshot(video_id='outlier_vid', snapshot_date=recent_time + timedelta(hours=2), views=600))
    
    session.commit()
    session.close()
    
    # Test dry run
    outliers = detect_outliers(multiplier=3.0, dry_run=True)
    assert len(outliers) == 1
    assert outliers[0][0] == 'outlier_vid'
    
    # Check no alert was created
    session = SessionLocal()
    alert = session.query(AlertsLog).filter_by(video_id='outlier_vid').first()
    assert alert is None
    session.close()
    
    # Test real run
    outliers = detect_outliers(multiplier=3.0, dry_run=False)
    assert len(outliers) == 1
    
    # Check alert was created
    session = SessionLocal()
    alert = session.query(AlertsLog).filter_by(video_id='outlier_vid').first()
    assert alert is not None
    assert 'high_velocity' in alert.message
    session.close()

def test_detect_outliers_no_duplicate():
    session = SessionLocal()
    
    # Create existing alert
    alert = AlertsLog(
        video_id='outlier_vid',
        alert_type='high_velocity',
        message='test'
    )
    session.add(alert)
    session.commit()
    session.close()
    
    # Run detection again - should not create duplicate
    outliers = detect_outliers(multiplier=3.0, dry_run=False)
    # Should still detect but not create new alert
    
    session = SessionLocal()
    alerts = session.query(AlertsLog).filter_by(video_id='outlier_vid').all()
    assert len(alerts) == 1  # Still only one
    session.close()