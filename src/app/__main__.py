import click
from .collector import collect_channel_data
from .transcripts import fetch_missing_transcripts
from .outliers import detect_outliers
from .runtime import (
    ConfigError,
    get_collection_interval_hours,
    load_settings,
    parse_channel_ids,
    run_collection_job,
    validate_runtime_config,
)
from .web import app as flask_app, maybe_start_scheduler, stop_scheduler
from ..models.database import Base, engine
from ..utils.notifications import send_test_notification as send_pushover_test_notification

@click.group()
def app():
    pass

@app.command()
@click.option('--channel', required=True, help='YouTube channel ID to collect data for')
def collect(channel):
    """Collect data for a YouTube channel."""
    try:
        validate_runtime_config([channel])
    except ConfigError as exc:
        raise click.ClickException(str(exc))
    collect_channel_data(channel)

@app.command()
@click.option('--missing', is_flag=True, help='Fetch transcripts for videos that don\'t have them')
def transcripts(missing):
    """Manage transcript collection."""
    if missing:
        fetch_missing_transcripts()
    else:
        click.echo("Use --missing to fetch missing transcripts")

@app.command()
@click.option('--multiplier', default=3.0, help='Multiplier for outlier detection (default: 3.0)')
@click.option('--dry-run', is_flag=True, help='Run detection without creating alerts')
@click.option('--send-notifications', is_flag=True, help='Send Pushover notifications for detected outliers')
def outliers(multiplier, dry_run, send_notifications):
    """Detect outlier videos based on view velocity."""
    outliers = detect_outliers(multiplier=multiplier, dry_run=dry_run, send_notifications=send_notifications)
    click.echo(f"Detected {len(outliers)} outliers")
    for video_id, velocity, baseline in outliers:
        click.echo(f"  {video_id}: {velocity:.1f} views/hr (baseline: {baseline:.1f})")

@app.command()
def send_test_notification():
    """Send a test Pushover notification."""
    if send_pushover_test_notification():
        click.echo("Test notification sent successfully")
    else:
        click.echo("Failed to send test notification")

@app.command(name='run-once')
@click.option('--channel', 'channels', multiple=True, help='YouTube channel ID to collect. Can be passed more than once. Defaults to YOUTUBE_CHANNEL_IDS.')
@click.option('--no-notifications', is_flag=True, help='Do not send Pushover notifications for outliers.')
def run_once(channels, no_notifications):
    """Run one full collection/transcript/outlier cycle."""
    Base.metadata.create_all(bind=engine)
    channel_ids = list(channels) or parse_channel_ids()
    try:
        validate_runtime_config(channel_ids)
    except ConfigError as exc:
        raise click.ClickException(str(exc))

    job = run_collection_job(channel_ids, send_notifications=not no_notifications)
    click.echo(f"Job {job.id} finished with status: {job.status}")
    if job.error_message:
        click.echo(f"Error: {job.error_message}")

@app.command(name='run')
@click.option('--host', default='0.0.0.0', help='Host to bind to (default: 0.0.0.0)')
@click.option('--port', default=5000, help='Port to bind to (default: 5000)')
@click.option('--debug', is_flag=True, help='Run Flask in debug mode without the reloader.')
@click.option('--channel', 'channels', multiple=True, help='YouTube channel ID to collect. Can be passed more than once. Defaults to YOUTUBE_CHANNEL_IDS.')
@click.option('--interval-hours', type=float, default=None, help='Collection interval in hours. Defaults to COLLECTION_INTERVAL_HOURS or 4.')
@click.option('--no-initial-collection', is_flag=True, help='Wait for the first interval before running collection.')
@click.option('--no-notifications', is_flag=True, help='Do not send Pushover notifications for outliers.')
def run_app(host, port, debug, channels, interval_hours, no_initial_collection, no_notifications):
    """Run the dashboard and background collection scheduler."""
    Base.metadata.create_all(bind=engine)
    settings = load_settings()
    channel_ids = list(channels) or settings.youtube_channel_ids
    interval = interval_hours if interval_hours is not None else get_collection_interval_hours()

    flask_app.config['SCHEDULER_OPTIONS'] = {
        'no_notifications': no_notifications,
        'no_initial_collection': no_initial_collection,
        'interval_hours': interval,
        'channel_ids': channel_ids,
    }

    try:
        validate_runtime_config(channel_ids)
    except ConfigError as exc:
        click.echo("Setup is incomplete. Open http://127.0.0.1:5000/setup to finish configuration.")
        click.echo(str(exc))
    else:
        settings.collection_interval_hours = interval
        maybe_start_scheduler()

    try:
        click.echo(f"Dashboard: http://{host}:{port}")
        click.echo(f"Scheduler interval: {interval:g} hour(s)")
        flask_app.run(host=host, port=port, debug=debug, use_reloader=False)
    finally:
        stop_scheduler()

@app.command()
@click.option('--host', default='0.0.0.0', help='Host to bind to (default: 0.0.0.0)')
@click.option('--port', default=5000, help='Port to bind to (default: 5000)')
@click.option('--debug', is_flag=True, help='Run in debug mode')
def web(host, port, debug):
    """Run only the Flask web dashboard, without the scheduler."""
    flask_app.run(host=host, port=port, debug=debug, use_reloader=False)

if __name__ == "__main__":
    app()
