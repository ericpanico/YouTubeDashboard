import click
from ..models.database import engine, Base
from ..models.models import Channel, Video, Transcript, ChannelSnapshot, VideoSnapshot, AlertsLog, JobRun, YouTubeApiCallLog
from sqlalchemy.orm import sessionmaker
from sqlalchemy import func
import os

@click.group()
def cli():
    pass

@cli.command()
def init_db():
    """Initialize the database and create all tables."""
    Base.metadata.create_all(bind=engine)
    click.echo("Database initialized successfully.")

@cli.command()
def status():
    """Show database status."""
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        # Check if tables exist
        tables = Base.metadata.tables.keys()
        click.echo(f"Database: {os.path.basename(engine.url.database)}")
        click.echo(f"Tables: {', '.join(tables)}")
        
        # Count records in each table
        counts = {}
        for table_name in tables:
            table = Base.metadata.tables[table_name]
            count = session.query(func.count(table.c.id)).scalar()
            counts[table_name] = count
        
        click.echo("Record counts:")
        for table, count in counts.items():
            click.echo(f"  {table}: {count}")
        
        # Last job run
        last_job = session.query(JobRun).order_by(JobRun.started_at.desc()).first()
        if last_job:
            click.echo(f"Last job run: {last_job.job_type} at {last_job.started_at} (status: {last_job.status})")
        else:
            click.echo("No job runs yet.")
    finally:
        session.close()

if __name__ == "__main__":
    cli()
