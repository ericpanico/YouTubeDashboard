# YouTube Intelligence Dashboard Architecture Proposal

## 1. Recommended Architecture

### Overview
The application will be a local web-based dashboard built with Flask for the web interface, combined with a background data collection system. We'll use SQLite for local data storage, ensuring portability and ease of setup on Linux.

### Key Components
- **Web App (Flask)**: Serves the dashboard UI, handles user interactions, and displays data.
- **Data Collector**: A separate Python script/module that fetches data from YouTube API and stores it in the database.
- **Scheduler**: Uses APScheduler to run collection jobs periodically (every few hours).
- **Database**: SQLite with tables for channels, videos, performance metrics, and transcripts.
- **Notification System**: Integrates with Pushover API for iPhone notifications on outliers.
- **Configuration**: Uses .env files for secure API key storage.

### Architecture Decisions

#### Flask Alone vs. Separate Collector/Scheduler
- **Challenge to Naive Design**: Using Flask alone for everything would require running the web server constantly and embedding background tasks, which is fragile and not scalable. Flask is synchronous and not ideal for long-running background jobs.
- **Recommendation**: Separate the data collection into a dedicated module with APScheduler. This allows the collector to run independently of the web app, improving reliability and maintainability. The web app can be started/stopped without affecting data collection.

#### Database Schema
- **Tables**:
  - `channels`: id, channel_id, name, subscribers, total_views, video_count, last_updated
  - `videos`: id, channel_id, video_id, title, url, publish_date, duration, is_short, last_updated
  - `video_metrics`: id, video_id, date, views, likes, comments
  - `transcripts`: id, video_id, transcript_text, language, last_updated
- **Rationale**: Normalized schema for easy querying. Separate metrics table allows historical tracking.

#### Modeling Video Performance Over Time (View Velocity)
- **Approach**: Store daily snapshots in `video_metrics`. Calculate velocity as (current_metric - previous_metric) / days_difference.
- **Outlier Detection**: Use statistical methods (e.g., z-score on velocity values) to identify unusually fast-performing videos.
- **Challenge**: YouTube API rate limits may prevent real-time tracking; we'll use periodic snapshots.

#### Transcript Collection
- **Method**: Use `youtube-transcript-api` library for fetching transcripts.
- **Handling Missing Captions**: Store NULL in transcript_text, flag videos as "transcript_available: false". Retry on next collection cycle if captions become available later.
- **Storage**: Store transcripts in the database for simplicity and searchability.

#### Secure Configuration
- **Approach**: Use `.env` file with `python-dotenv`. Store API keys, channel IDs, and other secrets there. Add `.env` to `.gitignore`.

#### Project Structure for Testing and Maintenance
- **Modular Design**: Separate concerns into packages (app, collector, models, utils).
- **Testing**: Use pytest for unit tests on data processing, API calls, and outlier detection.
- **Maintenance**: Clear separation allows easy updates to collection logic without touching the web app.

## 2. Phased MVP Build Plan

### Phase 1: Core Data Collection
- Set up database schema and models.
- Implement basic YouTube API integration for channel and video metadata.
- Build data collector script with manual trigger.

### Phase 2: Web Dashboard
- Create Flask app with basic channel/video listing.
- Add filtering and sorting.

### Phase 3: Performance Tracking
- Implement historical metrics storage.
- Add velocity calculation and outlier detection.

### Phase 4: Transcripts and Notifications
- Integrate transcript fetching.
- Add Pushover notifications for outliers.

### Phase 5: Scheduling and Polish
- Add APScheduler for automated collection.
- Improve UI, add error handling, and testing.

## 3. Proposed File/Folder Structure

```
youtube-dashboard/
├── .env                    # Environment variables (API keys, etc.)
├── .gitignore             # Ignore .env, __pycache__, etc.
├── requirements.txt       # Python dependencies
├── README.md              # Setup and usage instructions
├── ARCHITECTURE.md        # This file
├── app/                   # Flask web application
│   ├── __init__.py
│   ├── routes.py          # Web routes
│   ├── templates/         # Jinja2 templates
│   └── static/            # CSS, JS, images
├── collector/             # Data collection module
│   ├── __init__.py
│   ├── youtube_api.py     # YouTube API wrapper
│   ├── collector.py       # Main collection logic
│   └── scheduler.py       # APScheduler setup
├── models/                # Database models
│   ├── __init__.py
│   ├── database.py        # SQLite setup
│   └── models.py          # SQLAlchemy models
├── utils/                 # Utilities
│   ├── __init__.py
│   ├── config.py          # Configuration loading
│   └── notifications.py   # Pushover integration
└── tests/                 # Unit tests
    ├── __init__.py
    ├── test_collector.py
    └── test_models.py
```

## 4. Risks, API Limitations, and Manual Setup

### Risks
- **YouTube API Quotas**: Limited requests per day; may need to optimize collection frequency.
- **Rate Limiting**: API calls could fail if too frequent; implement exponential backoff.
- **Data Accuracy**: YouTube data changes; our snapshots may lag.
- **Pushover Dependency**: Requires internet for notifications; app works offline otherwise.

### API Limitations
- Transcripts only available if captions are enabled by creator.
- Channel stats may not update in real-time.
- Video metrics limited to public data.

### Manual Setup
- Obtain YouTube Data API v3 key from Google Cloud Console.
- Set up Pushover account and get API token/user key.
- Configure .env with API keys and channel IDs.
- Install Python dependencies via pip.
- Run database migrations manually (using SQLAlchemy).

## 5. Clear First Implementation Slice

**Start with Phase 1: Core Data Collection**

- Create the database schema and models.
- Implement YouTube API client for fetching channel info and recent videos.
- Build a simple collector script that can be run manually to populate the database.
- Focus on one channel initially for testing.

This slice establishes the data foundation without UI complexity, allowing early validation of API integration and storage.