import logging
import requests
import os
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

PUSHOVER_TOKEN = os.getenv('PUSHOVER_TOKEN')
PUSHOVER_USER = os.getenv('PUSHOVER_USER')

def send_pushover_notification(message: str, title: str = "YouTube Alert") -> bool:
    """Send a notification via Pushover."""
    pushover_token = os.getenv('PUSHOVER_TOKEN') or PUSHOVER_TOKEN
    pushover_user = os.getenv('PUSHOVER_USER') or PUSHOVER_USER
    if not pushover_token or not pushover_user:
        logger.error("Pushover credentials not configured")
        return False
    
    try:
        response = requests.post(
            "https://api.pushover.net/1/messages.json",
            data={
                "token": pushover_token,
                "user": pushover_user,
                "title": title,
                "message": message,
                "url": "",  # Will be set per alert
                "url_title": "View on YouTube"
            },
            timeout=10
        )
        
        if response.status_code == 200:
            logger.info("Pushover notification sent successfully")
            return True
        else:
            logger.error(f"Pushover API error: {response.status_code} - {response.text}")
            return False
            
    except Exception as e:
        logger.error(f"Failed to send Pushover notification: {str(e)}")
        return False

def send_test_notification() -> bool:
    """Send a test notification."""
    return send_pushover_notification(
        message="This is a test notification from YouTube Dashboard.",
        title="Test Notification"
    )

def send_outlier_alert(video_id: str, channel_name: str, video_title: str, current_views: int, ratio: float, youtube_url: str) -> bool:
    """Send an outlier alert notification."""
    message = f"""🚀 Outlier Detected!

Channel: {channel_name}
Video: {video_title}
Current Views: {current_views:,}
Ratio: {ratio:.1f}x baseline
URL: {youtube_url}"""
    
    return send_pushover_notification(
        message=message,
        title="YouTube Outlier Alert"
    )
