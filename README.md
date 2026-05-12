# YouTube Intelligence Dashboard

A local web application for monitoring YouTube channels and video performance.

## Quick Start

From the project root:

```bash
make setup
make run
```

Open <http://localhost:5000> and complete setup in the browser.

## Setup

The one-command setup path is:

```bash
make setup
```

This creates `venv`, installs dependencies, creates `.env` if needed, and initializes the SQLite database. You can finish configuration in the browser after starting the app.

Manual setup is still available:

1. Clone the repository and navigate to the project directory.

2. Create a Python virtual environment:
   ```bash
   python3 -m venv venv
   ```

3. Activate the virtual environment:
   ```bash
   source venv/bin/activate
   ```

4. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

5. Copy the environment file:
   ```bash
   cp .env.example .env
   ```

6. Initialize the database:
   ```bash
   python -m src.cli init-db
   ```

7. Run the dashboard and scheduler:
   ```bash
   python -m src.app run
   ```

   By default this starts the local Flask dashboard and runs collection every 4 hours. It also runs one collection cycle on startup, then pulls transcripts and detects outliers after collection.

8. Run tests:
   ```bash
   python -m pytest src/tests/
   ```

## Usage

- Run dashboard with scheduler: `make run`
- Run one collection cycle without starting the web server: `make once`
- Run only the web dashboard without the scheduler: `make web`
- Run tests: `make test`
- Check database status: `make status`
- Remove Python/test caches: `make clean`

The underlying Python commands are also available:

- Initialize database: `venv/bin/python -m src.cli init-db`
- Check status: `venv/bin/python -m src.cli status`
- Run dashboard with scheduler: `venv/bin/python -m src.app run`
- Run one collection cycle without starting the web server: `venv/bin/python -m src.app run-once`
- Run only the web dashboard without the scheduler: `venv/bin/python -m src.app web`

Most configuration can be changed in the browser at `/setup` or `/settings`.
Channel entries can be raw channel IDs, `youtube.com/channel/UC...` URLs, `@handles`, or `youtube.com/@handle` URLs. The app resolves them to canonical channel IDs before saving.

## API Cost and Quota

YouTube Data API usage is estimated and recorded locally for each API call. The dashboard shows today's estimated usage on `/settings`, and `/api/status` includes the same quota summary.

Normal personal use should stay within YouTube's free 10,000-unit daily quota. The app uses low-cost calls for routine collection:

- `channels.list`: 1 unit
- `playlistItems.list`: 1 unit
- `videos.list`: 1 unit

The app avoids `search.list` because it costs 100 units per call. If estimated usage reaches 8,000 units in a day, the settings page and status API will show a warning so you can reduce monitored channels or increase the collection interval before hitting the daily limit.

## Advanced Configuration

Configuration is stored locally in `.env`:

- `YOUTUBE_API_KEY`: YouTube Data API key.
- `YOUTUBE_CHANNEL_IDS`: Comma-separated channel IDs to monitor.
- `COLLECTION_INTERVAL_HOURS`: Collection interval. Defaults to `4`.
- `OUTLIER_MULTIPLIER`: Outlier threshold. Defaults to `3`.
- `PUSHOVER_TOKEN` and `PUSHOVER_USER`: Optional Pushover credentials for outlier alerts.

The app is intended for local use. Keep it bound to `127.0.0.1` or `localhost` unless authentication is added.

## Development

- Run tests: `python -m pytest src/tests/`
- Deactivate venv: `deactivate`

## Running with systemd later

Create a user service at `~/.config/systemd/user/youtube-dashboard.service`:

```ini
[Unit]
Description=YouTube Intelligence Dashboard
After=network-online.target

[Service]
WorkingDirectory=/home/eric/code/youtube-dashboard
EnvironmentFile=/home/eric/code/youtube-dashboard/.env
ExecStart=/home/eric/code/youtube-dashboard/venv/bin/python -m src.app run --host 127.0.0.1 --port 5000
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
```

Then enable and start it:

```bash
systemctl --user daemon-reload
systemctl --user enable --now youtube-dashboard.service
systemctl --user status youtube-dashboard.service
```
