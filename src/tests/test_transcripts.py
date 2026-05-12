import pytest
from datetime import datetime
from unittest.mock import patch, MagicMock
from ..app.transcripts import YtDlpProvider, fetch_transcript_for_video, fetch_missing_transcripts
from ..models.database import SessionLocal
from ..models.models import Transcript, Video

def test_parse_subtitle():
    provider = YtDlpProvider()
    
    # Sample VTT content
    vtt_content = """WEBVTT

1
00:00:00.000 --> 00:00:05.000
Hello world

2
00:00:05.000 --> 00:00:10.000
This is a test

3
00:00:10.000 --> 00:00:15.000
<b>With HTML</b> tags"""
    
    result = provider._parse_subtitle(vtt_content)
    assert "Hello world" in result
    assert "This is a test" in result
    assert "With HTML tags" in result
    assert "WEBVTT" not in result
    assert "-->" not in result

@patch('yt_dlp.YoutubeDL')
def test_get_transcript_success(mock_ydl_class):
    mock_ydl = MagicMock()
    mock_ydl_class.return_value.__enter__.return_value = mock_ydl
    
    mock_ydl.extract_info.return_value = {
        'subtitles': {
            'en': [{'url': 'http://example.com/sub.vtt'}]
        }
    }
    
    with patch('requests.get') as mock_get:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = """WEBVTT

1
00:00:00.000 --> 00:00:05.000
Test transcript"""
        mock_get.return_value = mock_response
        
        provider = YtDlpProvider()
        result = provider.get_transcript('https://youtube.com/watch?v=test')
        
        assert result['text'] == 'Test transcript'
        assert result['language'] == 'en'

@patch('yt_dlp.YoutubeDL')
def test_get_transcript_no_subtitles(mock_ydl_class):
    mock_ydl = MagicMock()
    mock_ydl_class.return_value.__enter__.return_value = mock_ydl
    
    mock_ydl.extract_info.return_value = {
        'subtitles': {},
        'automatic_captions': {}
    }
    
    provider = YtDlpProvider()
    with pytest.raises(ValueError, match="No suitable transcript found"):
        provider.get_transcript('https://youtube.com/watch?v=test')

@patch('src.app.transcripts.transcript_provider')
def test_fetch_transcript_for_video_success(mock_provider):
    mock_provider.get_transcript.return_value = {
        'text': 'This is a test transcript with multiple words.',
        'language': 'en'
    }
    
    # Create a test video
    session = SessionLocal()
    test_video = Video(
        video_id='test_vid',
        channel_id='test_chan',
        title='Test Video',
        url='https://youtube.com/watch?v=test_vid',
        publish_date=datetime(2023, 1, 1),
        duration=100,
        is_short=False
    )
    session.add(test_video)
    session.commit()
    session.close()
    
    fetch_transcript_for_video('test_vid')
    
    session = SessionLocal()
    transcript = session.query(Transcript).filter_by(video_id='test_vid').first()
    assert transcript is not None
    assert transcript.transcript_text == 'This is a test transcript with multiple words.'
    assert transcript.language == 'en'
    assert transcript.word_count == 8
    assert transcript.source_type == 'youtube'
    session.close()

@patch('src.app.transcripts.transcript_provider')
def test_fetch_transcript_for_video_no_transcript(mock_provider):
    mock_provider.get_transcript.side_effect = ValueError("No transcript")
    
    # Create a test video
    session = SessionLocal()
    test_video = Video(
        video_id='test_vid2',
        channel_id='test_chan',
        title='Test Video 2',
        url='https://youtube.com/watch?v=test_vid2',
        publish_date=datetime(2023, 1, 1),
        duration=100,
        is_short=False
    )
    session.add(test_video)
    session.commit()
    session.close()
    
    fetch_transcript_for_video('test_vid2')
    
    session = SessionLocal()
    transcript = session.query(Transcript).filter_by(video_id='test_vid2').first()
    assert transcript is not None
    assert transcript.transcript_text is None
    assert transcript.word_count == 0
    session.close()

def test_fetch_missing_transcripts():
    # Create videos without transcripts
    session = SessionLocal()
    
    # Video with transcript
    vid1 = Video(video_id='vid1', channel_id='chan1', title='Vid1', url='url1', publish_date=datetime(2023, 1, 1), duration=100, is_short=False)
    session.add(vid1)
    trans1 = Transcript(video_id='vid1', transcript_text='text', source_type='youtube')
    session.add(trans1)
    
    # Video without transcript
    vid2 = Video(video_id='vid2', channel_id='chan1', title='Vid2', url='url2', publish_date=datetime(2023, 1, 1), duration=100, is_short=False)
    session.add(vid2)
    
    session.commit()
    session.close()
    
    with patch('src.app.transcripts.fetch_transcript_for_video') as mock_fetch:
        fetch_missing_transcripts()
        mock_fetch.assert_called_once_with('vid2')
