import pytest
from unittest.mock import patch, MagicMock
from ..utils.notifications import send_pushover_notification, send_test_notification, send_outlier_alert

@patch('src.utils.notifications.PUSHOVER_TOKEN', 'fake_token')
@patch('src.utils.notifications.PUSHOVER_USER', 'fake_user')
@patch('src.utils.notifications.requests.post')
def test_send_pushover_notification_success(mock_post):
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_post.return_value = mock_response
    
    result = send_pushover_notification("Test message", "Test Title")
    assert result is True
    mock_post.assert_called_once()

@patch('src.utils.notifications.requests.post')
def test_send_pushover_notification_failure(mock_post):
    mock_response = MagicMock()
    mock_response.status_code = 400
    mock_response.text = "Bad Request"
    mock_post.return_value = mock_response
    
    result = send_pushover_notification("Test message")
    assert result is False

@patch('src.utils.notifications.requests.post')
def test_send_pushover_notification_exception(mock_post):
    mock_post.side_effect = Exception("Network error")
    
    result = send_pushover_notification("Test message")
    assert result is False

@patch('src.utils.notifications.send_pushover_notification')
def test_send_test_notification(mock_send):
    mock_send.return_value = True
    result = send_test_notification()
    assert result is True
    mock_send.assert_called_once()

@patch('src.utils.notifications.send_pushover_notification')
def test_send_outlier_alert(mock_send):
    mock_send.return_value = True
    result = send_outlier_alert(
        video_id="test_vid",
        channel_name="Test Channel",
        video_title="Test Video",
        current_views=1000,
        ratio=5.2,
        youtube_url="https://youtube.com/watch?v=test"
    )
    assert result is True
    
    # Check the call arguments
    call_args = mock_send.call_args
    assert call_args[1]['title'] == "YouTube Outlier Alert"
    message = call_args[1]['message']
    assert "Test Channel" in message
    assert "Test Video" in message
    assert "1,000" in message
    assert "5.2x" in message
    assert "https://youtube.com/watch?v=test" in message