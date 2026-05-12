import pytest
from unittest.mock import patch, MagicMock
from ..app.collector import get_or_create_channel, fetch_channel_stats, fetch_recent_videos, collect_channel_data, parse_duration
from ..models.database import SessionLocal
from ..models.models import Channel, Video, VideoSnapshot, ChannelSnapshot

def test_parse_duration():
    assert parse_duration('PT1M30S') == 90
    assert parse_duration('PT1H2M3S') == 3723
    assert parse_duration('PT30S') == 30
    assert parse_duration('Invalid') == 0

@patch('src.app.collector.get_youtube_service')
def test_get_or_create_channel_new(mock_get_youtube):
    mock_youtube = MagicMock()
    mock_get_youtube.return_value = mock_youtube
    mock_youtube.channels().list().execute.return_value = {
        'items': [{
            'snippet': {'title': 'Test Channel'},
            'statistics': {}
        }]
    }
    
    session = SessionLocal()
    session.query(Channel).filter_by(channel_id='test_id').delete()
    session.commit()
    session.close()
    
    channel = get_or_create_channel('test_id')
    assert channel.name == 'Test Channel'
    assert channel.channel_id == 'test_id'

@patch('src.app.collector.get_youtube_service')
def test_fetch_channel_stats(mock_get_youtube):
    mock_youtube = MagicMock()
    mock_get_youtube.return_value = mock_youtube
    mock_youtube.channels().list().execute.return_value = {
        'items': [{
            'statistics': {
                'subscriberCount': '1000',
                'viewCount': '50000',
                'videoCount': '50'
            }
        }]
    }
    
    fetch_channel_stats('test_id')
    
    session = SessionLocal()
    snapshot = session.query(ChannelSnapshot).filter_by(channel_id='test_id').order_by(ChannelSnapshot.id.desc()).first()
    assert snapshot.subscribers == 1000
    assert snapshot.total_views == 50000
    assert snapshot.video_count == 50
    session.close()

@patch('src.app.collector.get_youtube_service')
def test_fetch_recent_videos(mock_get_youtube):
    mock_youtube = MagicMock()
    mock_get_youtube.return_value = mock_youtube
    # Mock channel content details
    mock_youtube.channels().list().execute.return_value = {
        'items': [{
            'contentDetails': {
                'relatedPlaylists': {'uploads': 'PL_test'}
            }
        }]
    }
    
    # Mock playlist items
    mock_youtube.playlistItems().list().execute.return_value = {
        'items': [{
            'snippet': {
                'resourceId': {'videoId': 'vid1'},
                'publishedAt': '2023-01-01T00:00:00Z',
                'title': 'Test Video'
            }
        }]
    }
    
    # Mock video details
    mock_youtube.videos().list().execute.return_value = {
        'items': [{
            'id': 'vid1',
            'snippet': {
                'title': 'Test Video',
                'publishedAt': '2023-01-01T00:00:00Z'
            },
            'statistics': {
                'viewCount': '1000',
                'likeCount': '50',
                'commentCount': '10'
            },
            'contentDetails': {
                'duration': 'PT5M30S'
            }
        }]
    }
    
    fetch_recent_videos('test_id')
    
    session = SessionLocal()
    video = session.query(Video).filter_by(video_id='vid1').first()
    assert video.title == 'Test Video'
    assert video.duration == 330
    
    snapshot = session.query(VideoSnapshot).filter_by(video_id='vid1').first()
    assert snapshot.views == 1000
    assert snapshot.likes == 50
    assert snapshot.comments == 10
    session.close()

@patch('src.app.collector.get_youtube_service')
def test_collect_channel_data(mock_get_youtube):
    mock_youtube = MagicMock()
    mock_get_youtube.return_value = mock_youtube
    # Similar mocks as above
    mock_youtube.channels().list().execute.side_effect = [
        {'items': [{'snippet': {'title': 'Test Channel'}}]},  # for get_or_create
        {'items': [{'statistics': {'subscriberCount': '100'}}]},  # for stats
        {'items': [{'contentDetails': {'relatedPlaylists': {'uploads': 'PL_test'}}}]},  # for videos
    ]
    mock_youtube.playlistItems().list().execute.return_value = {'items': []}
    
    collect_channel_data('test_id')
    # Should not raise error