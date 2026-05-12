import threading

from flask import Flask, render_template, request, jsonify, abort, redirect, url_for
from datetime import datetime, time
from ..models.database import SessionLocal
from ..models.models import (
    AlertsLog,
    Channel,
    ChannelSnapshot,
    JobRun,
    Transcript,
    Video,
    VideoSnapshot,
)
from ..utils.notifications import send_test_notification
from ..app.config import (
    AppSettings,
    ConfigError,
    format_number,
    is_setup_complete,
    load_settings,
    mask_secret,
    normalize_channel_entries,
    save_settings,
    validate_youtube_settings,
)
from ..app.outliers import calculate_velocity
from ..app.quota import get_job_quota_units, get_quota_summary
from ..app.runtime import RuntimeScheduler, run_collection_job, validate_runtime_config

app = Flask(__name__, template_folder='templates', static_folder='static')
_scheduler_lock = threading.Lock()

def get_db():
    return SessionLocal()

def parse_date_filter(value, end_of_day=False):
    """Parse a YYYY-MM-DD query parameter into a datetime, returning None on bad input."""
    if not value:
        return None
    try:
        parsed_date = datetime.fromisoformat(value).date()
    except ValueError:
        return None
    return datetime.combine(parsed_date, time.max if end_of_day else time.min)

def latest_video_snapshot(db, video_id):
    return db.query(VideoSnapshot).filter_by(
        video_id=video_id
    ).order_by(VideoSnapshot.snapshot_date.desc()).first()

def snapshot_summary(snapshots):
    if not snapshots:
        return {
            'first': None,
            'latest': None,
            'views_gained': 0,
            'likes_gained': 0,
            'comments_gained': 0,
        }

    first = snapshots[0]
    latest = snapshots[-1]
    return {
        'first': first,
        'latest': latest,
        'views_gained': (latest.views or 0) - (first.views or 0),
        'likes_gained': (latest.likes or 0) - (first.likes or 0),
        'comments_gained': (latest.comments or 0) - (first.comments or 0),
    }

def settings_to_form(settings):
    return {
        'youtube_api_key': '',
        'youtube_api_key_masked': mask_secret(settings.youtube_api_key),
        'channels': '\n'.join(settings.youtube_channel_inputs or settings.youtube_channel_ids),
        'collection_interval_hours': format_number(settings.collection_interval_hours),
        'outlier_multiplier': format_number(settings.outlier_multiplier),
        'pushover_token': '',
        'pushover_token_masked': mask_secret(settings.pushover_token),
        'pushover_user': '',
        'pushover_user_masked': mask_secret(settings.pushover_user),
    }

def build_settings_from_form(existing, require_api_key=False):
    api_key = request.form.get('youtube_api_key', '').strip()
    pushover_token = request.form.get('pushover_token', '').strip()
    pushover_user = request.form.get('pushover_user', '').strip()
    channel_ids = normalize_channel_entries(request.form.get('channels', ''))

    if not api_key and not require_api_key:
        api_key = existing.youtube_api_key
    if not pushover_token:
        pushover_token = existing.pushover_token
    if not pushover_user:
        pushover_user = existing.pushover_user

    try:
        interval = float(request.form.get('collection_interval_hours', existing.collection_interval_hours))
        multiplier = float(request.form.get('outlier_multiplier', existing.outlier_multiplier))
    except ValueError:
        raise ConfigError("Collection interval and outlier multiplier must be numbers.")

    if interval <= 0:
        raise ConfigError("Collection interval must be greater than 0.")
    if multiplier <= 0:
        raise ConfigError("Outlier multiplier must be greater than 0.")

    return AppSettings(
        youtube_api_key=api_key,
        youtube_channel_ids=channel_ids,
        youtube_channel_inputs=channel_ids,
        collection_interval_hours=interval,
        outlier_multiplier=multiplier,
        pushover_token=pushover_token,
        pushover_user=pushover_user,
        database_url=existing.database_url,
    )

def maybe_start_scheduler():
    options = app.config.get('SCHEDULER_OPTIONS')
    if not options:
        return False

    with _scheduler_lock:
        existing_scheduler = app.config.get('RUNTIME_SCHEDULER')
        if existing_scheduler:
            return True

        settings = load_settings()
        try:
            validate_runtime_config(settings.youtube_channel_ids)
        except ConfigError:
            return False

        scheduler = RuntimeScheduler(
            options.get('channel_ids') or settings.youtube_channel_ids,
            interval_hours=options.get('interval_hours') or settings.collection_interval_hours,
            send_notifications=not options.get('no_notifications', False),
            run_on_start=not options.get('no_initial_collection', False),
        )
        scheduler.start()
        app.config['RUNTIME_SCHEDULER'] = scheduler
        return True

def stop_scheduler():
    with _scheduler_lock:
        scheduler = app.config.pop('RUNTIME_SCHEDULER', None)
        if scheduler:
            scheduler.stop()

@app.before_request
def require_setup():
    allowed = {'setup', 'api_status'}
    if request.endpoint in allowed or request.endpoint == 'static':
        return None
    if not is_setup_complete():
        return redirect(url_for('setup'))
    return None

@app.route('/setup', methods=['GET', 'POST'])
def setup():
    settings = load_settings()
    message = None
    errors = []
    form = settings_to_form(settings)

    if request.method == 'POST':
        form.update({
            'youtube_api_key': '',
            'channels': request.form.get('channels', ''),
            'collection_interval_hours': request.form.get('collection_interval_hours', form['collection_interval_hours']),
            'outlier_multiplier': request.form.get('outlier_multiplier', form['outlier_multiplier']),
            'pushover_token': '',
            'pushover_user': '',
        })
        try:
            updated = build_settings_from_form(settings, require_api_key=True)
            resolutions = validate_youtube_settings(updated.youtube_api_key, updated.youtube_channel_ids)
            updated.youtube_channel_ids = [resolution.channel_id for resolution in resolutions]
            updated.youtube_channel_inputs = [resolution.original_input for resolution in resolutions]
            save_settings(updated)
            maybe_start_scheduler()
            return redirect(url_for('index'))
        except ConfigError as exc:
            errors = str(exc).splitlines()

    return render_template(
        'setup.html',
        form=form,
        errors=errors,
        message=message,
        setup_complete=is_setup_complete(settings),
    )

@app.route('/settings', methods=['GET', 'POST'])
def settings_page():
    settings = load_settings()
    form = settings_to_form(settings)
    errors = []
    message = None

    if request.method == 'POST':
        action = request.form.get('action', 'save')
        try:
            if action == 'send_test_notification':
                if not settings.pushover_token or not settings.pushover_user:
                    raise ConfigError("Pushover token and user key are required before sending a test.")
                if send_test_notification():
                    message = "Test notification sent."
                else:
                    raise ConfigError("Pushover test failed. Check your token and user key.")
            elif action == 'run_collection':
                validate_runtime_config(settings.youtube_channel_ids)
                job = run_collection_job(settings.youtube_channel_ids)
                message = f"Collection job {job.id} finished with status: {job.status}."
                if job.error_message:
                    errors = [job.error_message]
            else:
                form.update({
                    'channels': request.form.get('channels', ''),
                    'collection_interval_hours': request.form.get('collection_interval_hours', form['collection_interval_hours']),
                    'outlier_multiplier': request.form.get('outlier_multiplier', form['outlier_multiplier']),
                })
                updated = build_settings_from_form(settings)
                resolutions = validate_youtube_settings(updated.youtube_api_key, updated.youtube_channel_ids)
                updated.youtube_channel_ids = [resolution.channel_id for resolution in resolutions]
                updated.youtube_channel_inputs = [resolution.original_input for resolution in resolutions]
                save_settings(updated)
                maybe_start_scheduler()
                settings = updated
                form = settings_to_form(settings)
                message = "Settings saved."
        except ConfigError as exc:
            errors = str(exc).splitlines()

    return render_template(
        'settings.html',
        form=form,
        errors=errors,
        message=message,
        quota_summary=get_quota_summary(),
    )

@app.route('/')
def index():
    """Home page with monitored channels."""
    db = get_db()
    try:
        channels = db.query(Channel).order_by(Channel.name).all()
        
        # Get latest stats for each channel
        channel_stats = []
        for channel in channels:
            latest_snapshot = db.query(ChannelSnapshot).filter_by(
                channel_id=channel.channel_id
            ).order_by(ChannelSnapshot.snapshot_date.desc()).first()
            
            video_count = db.query(Video).filter_by(channel_id=channel.channel_id).count()
            latest_video = db.query(Video).filter_by(
                channel_id=channel.channel_id
            ).order_by(Video.publish_date.desc()).first()
            
            channel_stats.append({
                'channel': channel,
                'snapshot': latest_snapshot,
                'video_count': video_count,
                'latest_video': latest_video,
            })
        
        return render_template('index.html', channel_stats=channel_stats)
    finally:
        db.close()

@app.route('/channel/<channel_id>')
def channel_detail(channel_id):
    """Channel detail page with videos."""
    db = get_db()
    try:
        channel = db.query(Channel).filter_by(channel_id=channel_id).first()
        if not channel:
            abort(404)
        
        # Get filter parameters
        date_from = parse_date_filter(request.args.get('date_from'))
        date_to = parse_date_filter(request.args.get('date_to'), end_of_day=True)
        video_type = request.args.get('type', 'all')  # all, shorts, long
        outliers_only = request.args.get('outliers_only', 'false') == 'true'
        sort_by = request.args.get('sort', 'publish_date')  # publish_date, views, velocity
        
        # Build query
        query = db.query(Video).filter_by(channel_id=channel_id)
        
        if date_from:
            query = query.filter(Video.publish_date >= date_from)
        if date_to:
            query = query.filter(Video.publish_date <= date_to)
        
        if video_type == 'shorts':
            query = query.filter(Video.is_short.is_(True))
        elif video_type == 'long':
            query = query.filter(Video.is_short.is_(False))
        
        videos = query.all()
        
        # Add computed fields
        video_data = []
        for video in videos:
            latest_snapshot = latest_video_snapshot(db, video.video_id)
            
            snapshots = db.query(VideoSnapshot).filter_by(
                video_id=video.video_id
            ).order_by(VideoSnapshot.snapshot_date).all()
            velocity = calculate_velocity(snapshots) if len(snapshots) >= 2 else 0
            
            is_outlier = db.query(AlertsLog).filter(
                AlertsLog.video_id == video.video_id,
                AlertsLog.alert_type == 'high_velocity'
            ).first() is not None
            
            if outliers_only and not is_outlier:
                continue
            
            video_data.append({
                'video': video,
                'snapshot': latest_snapshot,
                'velocity': velocity,
                'is_outlier': is_outlier,
                'snapshot_count': len(snapshots),
            })
        
        # Sort
        if sort_by == 'views':
            video_data.sort(key=lambda x: x['snapshot'].views if x['snapshot'] else 0, reverse=True)
        elif sort_by == 'velocity':
            video_data.sort(key=lambda x: x['velocity'], reverse=True)
        else:  # publish_date
            video_data.sort(key=lambda x: x['video'].publish_date or datetime.min, reverse=True)
        
        return render_template(
            'channel_detail.html',
            channel=channel,
            videos=video_data,
            filters={
                'date_from': request.args.get('date_from', ''),
                'date_to': request.args.get('date_to', ''),
                'type': video_type,
                'sort': sort_by,
                'outliers_only': outliers_only,
            },
        )
    finally:
        db.close()

@app.route('/video/<video_id>')
def video_detail(video_id):
    """Video detail page with metadata and transcript."""
    db = get_db()
    try:
        video = db.query(Video).filter_by(video_id=video_id).first()
        if not video:
            abort(404)
        
        channel = db.query(Channel).filter_by(channel_id=video.channel_id).first()
        if not channel:
            abort(404)
        
        # Get snapshots
        snapshots = db.query(VideoSnapshot).filter_by(video_id=video_id).order_by(
            VideoSnapshot.snapshot_date
        ).all()
        
        # Calculate velocity
        velocity = calculate_velocity(snapshots) if len(snapshots) >= 2 else 0
        
        # Get transcript
        transcript = db.query(Transcript).filter_by(video_id=video_id).first()
        
        # Get alerts
        alerts = db.query(AlertsLog).filter_by(video_id=video_id).all()
        
        return render_template('video_detail.html', 
                             video=video, 
                             channel=channel, 
                             snapshots=snapshots,
                             summary=snapshot_summary(snapshots),
                             velocity=velocity,
                             transcript=transcript,
                             alerts=alerts)
    finally:
        db.close()

@app.route('/outliers')
def outliers_page():
    """Page showing detected outliers."""
    db = get_db()
    try:
        alerts = db.query(AlertsLog).filter(
            AlertsLog.alert_type == 'high_velocity'
        ).order_by(AlertsLog.sent_at.desc()).all()
        
        alert_data = []
        for alert in alerts:
            video = db.query(Video).filter_by(video_id=alert.video_id).first()
            channel = db.query(Channel).filter_by(channel_id=video.channel_id).first() if video else None
            latest_snapshot = latest_video_snapshot(db, alert.video_id) if video else None
            snapshots = db.query(VideoSnapshot).filter_by(
                video_id=alert.video_id
            ).order_by(VideoSnapshot.snapshot_date).all() if video else []
            velocity = calculate_velocity(snapshots) if len(snapshots) >= 2 else 0
            
            alert_data.append({
                'alert': alert,
                'video': video,
                'channel': channel,
                'snapshot': latest_snapshot,
                'velocity': velocity,
            })
        
        return render_template('outliers.html', alerts=alert_data)
    finally:
        db.close()

@app.route('/api/status')
def api_status():
    """API endpoint showing last job runs."""
    db = get_db()
    try:
        # Get last 10 job runs
        jobs = db.query(JobRun).order_by(JobRun.started_at.desc()).limit(10).all()
        
        job_data = []
        for job in jobs:
            job_data.append({
                'job_type': job.job_type,
                'started_at': job.started_at.isoformat() if job.started_at else None,
                'completed_at': job.completed_at.isoformat() if job.completed_at else None,
                'status': job.status,
                'error': job.error_message,
                'estimated_quota_units': get_job_quota_units(job.id),
            })
        
        return jsonify({
            'jobs': job_data,
            'quota': get_quota_summary(),
            'timestamp': datetime.utcnow().isoformat()
        })
    finally:
        db.close()

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
