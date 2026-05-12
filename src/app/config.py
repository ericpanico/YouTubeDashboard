import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional
from urllib.parse import urlparse

from dotenv import load_dotenv
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .quota import execute_youtube_request

ENV_PATH = Path(".env")
DEFAULT_DATABASE_URL = "sqlite:///youtube_dashboard.db"
DEFAULT_COLLECTION_INTERVAL_HOURS = 4.0
DEFAULT_OUTLIER_MULTIPLIER = 3.0

PLACEHOLDER_API_KEYS = {"your_youtube_api_key_here"}
PLACEHOLDER_CHANNEL_IDS = {"channel_id_1,channel_id_2"}
CHANNEL_ID_RE = re.compile(r"^UC[a-zA-Z0-9_-]{20,}$")
HANDLE_RE = re.compile(r"^@[a-zA-Z0-9._-]{3,30}$")
CHANNEL_INPUT_SEPARATOR = "||"


class ConfigError(Exception):
    """Raised when local app configuration is missing or invalid."""


@dataclass
class AppSettings:
    youtube_api_key: str = ""
    youtube_channel_ids: List[str] = None
    youtube_channel_inputs: List[str] = None
    collection_interval_hours: float = DEFAULT_COLLECTION_INTERVAL_HOURS
    outlier_multiplier: float = DEFAULT_OUTLIER_MULTIPLIER
    pushover_token: str = ""
    pushover_user: str = ""
    database_url: str = DEFAULT_DATABASE_URL

    def __post_init__(self):
        if self.youtube_channel_ids is None:
            self.youtube_channel_ids = []
        if self.youtube_channel_inputs is None:
            self.youtube_channel_inputs = []


@dataclass
class ChannelResolution:
    original_input: str
    channel_id: str
    name: str


def load_settings() -> AppSettings:
    load_dotenv(ENV_PATH, override=False)
    channel_ids = parse_channel_ids(os.getenv("YOUTUBE_CHANNEL_IDS", ""))
    return AppSettings(
        youtube_api_key=os.getenv("YOUTUBE_API_KEY", "").strip(),
        youtube_channel_ids=channel_ids,
        youtube_channel_inputs=parse_channel_inputs(os.getenv("YOUTUBE_CHANNEL_INPUTS", "")) or channel_ids,
        collection_interval_hours=parse_float(
            os.getenv("COLLECTION_INTERVAL_HOURS"),
            DEFAULT_COLLECTION_INTERVAL_HOURS,
        ),
        outlier_multiplier=parse_float(
            os.getenv("OUTLIER_MULTIPLIER"),
            DEFAULT_OUTLIER_MULTIPLIER,
        ),
        pushover_token=os.getenv("PUSHOVER_TOKEN", "").strip(),
        pushover_user=os.getenv("PUSHOVER_USER", "").strip(),
        database_url=os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL).strip() or DEFAULT_DATABASE_URL,
    )


def parse_float(value: Optional[str], default: float) -> float:
    if not value:
        return default
    try:
        parsed = float(value)
    except ValueError:
        return default
    return parsed if parsed > 0 else default


def parse_channel_ids(value: Optional[str] = None) -> List[str]:
    raw_value = os.getenv("YOUTUBE_CHANNEL_IDS", "") if value is None else value
    if not raw_value:
        return []
    return [item.strip() for item in raw_value.split(",") if item.strip()]


def parse_channel_inputs(value: Optional[str] = None) -> List[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(CHANNEL_INPUT_SEPARATOR) if item.strip()]


def parse_channel_input_lines(raw_value: str) -> List[str]:
    return [line.strip() for line in raw_value.replace(",", "\n").splitlines() if line.strip()]


def normalize_channel_entries(raw_value: str) -> List[str]:
    channel_inputs = []
    unsupported = []

    for entry in parse_channel_input_lines(raw_value):
        if channel_id_from_entry(entry) or handle_from_entry(entry):
            channel_inputs.append(entry)
        else:
            unsupported.append(entry)

    if unsupported:
        raise ConfigError(
            "Use channel IDs, @handles, youtube.com/@handle URLs, or youtube.com/channel/UC... URLs. "
            f"Please replace: {', '.join(unsupported)}"
        )

    return list(dict.fromkeys(channel_inputs))


def channel_id_from_entry(entry: str) -> Optional[str]:
    if CHANNEL_ID_RE.match(entry):
        return entry

    parsed = urlparse(entry)
    host = parsed.netloc.lower()
    if parsed.scheme and (host == "youtube.com" or host.endswith(".youtube.com")):
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) >= 2 and parts[0].lower() == "channel" and CHANNEL_ID_RE.match(parts[1]):
            return parts[1]

    return None


def handle_from_entry(entry: str) -> Optional[str]:
    if HANDLE_RE.match(entry):
        return entry

    parsed = urlparse(entry)
    host = parsed.netloc.lower()
    if parsed.scheme and (host == "youtube.com" or host.endswith(".youtube.com")):
        parts = [part for part in parsed.path.split("/") if part]
        if parts and HANDLE_RE.match(parts[0]):
            return parts[0]

    return None


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}...{value[-4:]}"


def is_setup_complete(settings: Optional[AppSettings] = None) -> bool:
    current = settings or load_settings()
    return bool(
        current.youtube_api_key
        and current.youtube_api_key not in PLACEHOLDER_API_KEYS
        and current.youtube_channel_ids
        and ",".join(current.youtube_channel_ids) not in PLACEHOLDER_CHANNEL_IDS
    )


def validate_runtime_config(channel_ids: Iterable[str], api_key: Optional[str] = None) -> None:
    settings = load_settings()
    key = (api_key if api_key is not None else settings.youtube_api_key).strip()
    channels = list(channel_ids)

    errors = []
    if not key or key in PLACEHOLDER_API_KEYS:
        errors.append("YOUTUBE_API_KEY is required.")
    if not channels or ",".join(channels) in PLACEHOLDER_CHANNEL_IDS:
        errors.append("YOUTUBE_CHANNEL_IDS must include at least one channel ID.")

    if errors:
        raise ConfigError("\n".join(errors))


def get_collection_interval_hours(value: Optional[str] = None) -> float:
    raw_value = value if value is not None else os.getenv("COLLECTION_INTERVAL_HOURS")
    return parse_float(raw_value, DEFAULT_COLLECTION_INTERVAL_HOURS)


def validate_youtube_settings(api_key: str, channel_inputs: List[str]) -> List[ChannelResolution]:
    validate_runtime_config(channel_inputs, api_key=api_key)

    try:
        service = build("youtube", "v3", developerKey=api_key)
        resolutions = resolve_channel_inputs(service, channel_inputs)
    except HttpError as exc:
        raise ConfigError(f"YouTube validation failed: {humanize_http_error(exc)}")
    except Exception as exc:
        if isinstance(exc, ConfigError):
            raise
        raise ConfigError(f"YouTube validation failed: {exc}")

    return resolutions


def resolve_channel_inputs(service, channel_inputs: List[str]) -> List[ChannelResolution]:
    entries = [entry.strip() for entry in channel_inputs if entry and entry.strip()]
    errors = []
    resolutions_by_input: Dict[str, ChannelResolution] = {}
    id_inputs = []
    handle_inputs = []

    for index, entry in enumerate(entries, start=1):
        channel_id = channel_id_from_entry(entry)
        handle = handle_from_entry(entry)
        if channel_id:
            id_inputs.append((index, entry, channel_id))
        elif handle:
            handle_inputs.append((index, entry, handle))
        else:
            errors.append(
                f"Line {index} ({entry}): use a channel ID, @handle, youtube.com/@handle URL, or youtube.com/channel/UC... URL."
            )

    if id_inputs:
        for chunk_start in range(0, len(id_inputs), 50):
            chunk = id_inputs[chunk_start:chunk_start + 50]
            response = execute_youtube_request(
                service.channels().list(
                    part="snippet",
                    id=",".join(channel_id for _, _, channel_id in chunk),
                    maxResults=len(chunk),
                ),
                "channels.list",
                context="channel ID validation",
            )
            found = {
                item["id"]: item.get("snippet", {}).get("title", item["id"])
                for item in response.get("items", [])
            }
            for index, entry, channel_id in chunk:
                name = found.get(channel_id)
                if name:
                    resolutions_by_input[entry] = ChannelResolution(entry, channel_id, name)
                else:
                    errors.append(f"Line {index} ({entry}): no channel found for ID {channel_id}.")

    for index, entry, handle in handle_inputs:
        response = execute_youtube_request(
            service.channels().list(
                part="snippet",
                forHandle=handle,
                maxResults=1,
            ),
            "channels.list",
            context="handle validation",
        )
        items = response.get("items", [])
        if not items:
            errors.append(f"Line {index} ({entry}): no channel found for handle {handle}.")
            continue
        item = items[0]
        resolutions_by_input[entry] = ChannelResolution(
            original_input=entry,
            channel_id=item["id"],
            name=item.get("snippet", {}).get("title", item["id"]),
        )

    if errors:
        raise ConfigError("\n".join(errors))

    deduped = {}
    for entry in entries:
        resolution = resolutions_by_input[entry]
        deduped.setdefault(resolution.channel_id, resolution)
    return list(deduped.values())


def humanize_http_error(exc: HttpError) -> str:
    status = getattr(exc.resp, "status", None)
    if status in (400, 403):
        return "the API key was rejected or the YouTube Data API is not enabled for it."
    if status == 404:
        return "one or more channels could not be found."
    return str(exc)


def save_settings(settings: AppSettings) -> None:
    values = {
        "YOUTUBE_API_KEY": settings.youtube_api_key,
        "YOUTUBE_CHANNEL_IDS": ",".join(settings.youtube_channel_ids),
        "YOUTUBE_CHANNEL_INPUTS": CHANNEL_INPUT_SEPARATOR.join(settings.youtube_channel_inputs),
        "PUSHOVER_TOKEN": settings.pushover_token,
        "PUSHOVER_USER": settings.pushover_user,
        "DATABASE_URL": settings.database_url or DEFAULT_DATABASE_URL,
        "COLLECTION_INTERVAL_HOURS": format_number(settings.collection_interval_hours),
        "OUTLIER_MULTIPLIER": format_number(settings.outlier_multiplier),
    }

    content = "\n".join(
        [
            "# YouTube API Configuration",
            f"YOUTUBE_API_KEY={values['YOUTUBE_API_KEY']}",
            f"YOUTUBE_CHANNEL_IDS={values['YOUTUBE_CHANNEL_IDS']}",
            f"YOUTUBE_CHANNEL_INPUTS={values['YOUTUBE_CHANNEL_INPUTS']}",
            "",
            "# Pushover Notifications",
            f"PUSHOVER_TOKEN={values['PUSHOVER_TOKEN']}",
            f"PUSHOVER_USER={values['PUSHOVER_USER']}",
            "",
            "# Database",
            f"DATABASE_URL={values['DATABASE_URL']}",
            "",
            "# Runtime",
            f"COLLECTION_INTERVAL_HOURS={values['COLLECTION_INTERVAL_HOURS']}",
            f"OUTLIER_MULTIPLIER={values['OUTLIER_MULTIPLIER']}",
            "",
        ]
    )
    ENV_PATH.write_text(content)
    try:
        ENV_PATH.chmod(0o600)
    except OSError:
        pass

    for key, value in values.items():
        os.environ[key] = value


def format_number(value: float) -> str:
    return f"{value:g}"
