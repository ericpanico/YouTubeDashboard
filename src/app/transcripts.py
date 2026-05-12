import logging
import re
from abc import ABC, abstractmethod
from datetime import datetime
import yt_dlp
from ..models.database import SessionLocal
from ..models.models import Transcript, Video

logger = logging.getLogger(__name__)

class TranscriptProvider(ABC):
    @abstractmethod
    def get_transcript(self, video_url: str) -> dict:
        """Return dict with 'text', 'language', or raise exception if not available."""
        pass

class YtDlpProvider(TranscriptProvider):
    def get_transcript(self, video_url: str) -> dict:
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'writesubtitles': True,
            'writeautomaticsub': True,
            'subtitleslangs': ['en', 'en-US', 'en-GB'],  # Prefer English
            'skip_download': True,
        }
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            try:
                info = ydl.extract_info(video_url, download=False)
                subtitles = info.get('subtitles', {})
                automatic_captions = info.get('automatic_captions', {})
                
                # Try manual subtitles first, then automatic
                for lang in ['en', 'en-US', 'en-GB']:
                    if lang in subtitles:
                        sub_info = subtitles[lang]
                        if sub_info:
                            # Download the subtitle
                            sub_url = sub_info[0]['url']
                            import requests
                            response = requests.get(sub_url)
                            if response.status_code == 200:
                                text = self._parse_subtitle(response.text)
                                return {'text': text, 'language': lang}
                    
                    if lang in automatic_captions:
                        sub_info = automatic_captions[lang]
                        if sub_info:
                            sub_url = sub_info[0]['url']
                            import requests
                            response = requests.get(sub_url)
                            if response.status_code == 200:
                                text = self._parse_subtitle(response.text)
                                return {'text': text, 'language': lang}
                
                raise ValueError("No suitable transcript found")
            except Exception as e:
                raise ValueError(f"Failed to get transcript: {str(e)}")
    
    def _parse_subtitle(self, subtitle_text: str) -> str:
        """Parse subtitle text, remove timestamps, clean up."""
        # For VTT format, remove headers and timestamps
        lines = subtitle_text.split('\n')
        cleaned_lines = []
        for line in lines:
            line = line.strip()
            if not line or line.isdigit() or '-->' in line or line.startswith('WEBVTT'):
                continue
            # Remove HTML tags if any
            line = re.sub(r'<[^>]+>', '', line)
            cleaned_lines.append(line)
        
        text = ' '.join(cleaned_lines)
        # Clean up extra spaces
        text = re.sub(r'\s+', ' ', text).strip()
        return text

# Global provider instance
transcript_provider = YtDlpProvider()

def fetch_transcript_for_video(video_id: str):
    """Fetch and store transcript for a single video."""
    session = SessionLocal()
    try:
        video = session.query(Video).filter_by(video_id=video_id).first()
        if not video:
            logger.warning(f"Video {video_id} not found")
            return
        
        # Check if transcript already exists
        existing = session.query(Transcript).filter_by(video_id=video_id).first()
        if existing:
            logger.info(f"Transcript already exists for {video_id}")
            return
        
        try:
            result = transcript_provider.get_transcript(video.url)
            word_count = len(result['text'].split()) if result['text'] else 0
            
            transcript = Transcript(
                video_id=video_id,
                transcript_text=result['text'],
                source_type='youtube',
                language=result.get('language'),
                word_count=word_count,
                pulled_at=datetime.utcnow()
            )
            session.add(transcript)
            session.commit()
            logger.info(f"Stored transcript for {video_id} ({word_count} words)")
        except ValueError as e:
            logger.warning(f"No transcript for {video_id}: {str(e)}")
            # Store empty transcript to mark as attempted
            transcript = Transcript(
                video_id=video_id,
                transcript_text=None,
                source_type='youtube',
                language=None,
                word_count=0,
                pulled_at=datetime.utcnow()
            )
            session.add(transcript)
            session.commit()
    except Exception as e:
        logger.error(f"Error fetching transcript for {video_id}: {str(e)}")
    finally:
        session.close()

def fetch_missing_transcripts():
    """Fetch transcripts for videos that don't have them."""
    session = SessionLocal()
    try:
        # Find videos without transcripts
        videos_without_transcripts = session.query(Video.video_id).outerjoin(
            Transcript, Video.video_id == Transcript.video_id
        ).filter(Transcript.id.is_(None)).all()
        
        video_ids = [v[0] for v in videos_without_transcripts]
        logger.info(f"Found {len(video_ids)} videos without transcripts")
        
        for video_id in video_ids:
            fetch_transcript_for_video(video_id)
    finally:
        session.close()