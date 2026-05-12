import pytest
from datetime import datetime, timedelta
from ..app.web import app

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "test_key")
    monkeypatch.setenv("YOUTUBE_CHANNEL_IDS", "UC12345678901234567890")
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client

def test_missing_config_redirects_to_setup(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "your_youtube_api_key_here")
    monkeypatch.setenv("YOUTUBE_CHANNEL_IDS", "channel_id_1,channel_id_2")
    app.config['TESTING'] = True
    with app.test_client() as client:
        response = client.get('/')
        assert response.status_code == 302
        assert response.headers['Location'].endswith('/setup')

def test_setup_page_loads_without_config(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "your_youtube_api_key_here")
    monkeypatch.setenv("YOUTUBE_CHANNEL_IDS", "channel_id_1,channel_id_2")
    app.config['TESTING'] = True
    with app.test_client() as client:
        response = client.get('/setup')
        assert response.status_code == 200
        assert b'First-Run Setup' in response.data

def test_index_page(client):
    """Test that the index page loads."""
    response = client.get('/')
    assert response.status_code == 200
    assert b'Monitored Channels' in response.data

def test_channel_detail_not_found(client):
    """Test that a non-existent channel returns 404."""
    response = client.get('/channel/nonexistent')
    assert response.status_code == 404

def test_video_detail_not_found(client):
    """Test that a non-existent video returns 404."""
    response = client.get('/video/nonexistent')
    assert response.status_code == 404

def test_outliers_page(client):
    """Test that the outliers page loads."""
    response = client.get('/outliers')
    assert response.status_code == 200
    assert b'Outliers' in response.data

def test_api_status(client):
    """Test the API status endpoint."""
    response = client.get('/api/status')
    assert response.status_code == 200
    data = response.get_json()
    assert 'jobs' in data
    assert 'quota' in data
    assert 'timestamp' in data
    assert isinstance(data['jobs'], list)
    assert 'total_units' in data['quota']
