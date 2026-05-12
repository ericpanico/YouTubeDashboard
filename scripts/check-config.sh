#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ ! -f ".env" ]; then
    echo "Configuration error: .env does not exist." >&2
    echo "Run 'make setup', then edit .env with your YouTube API key and channel IDs." >&2
    exit 1
fi

read_env_value() {
    local key="$1"
    local line
    line="$(grep -E "^${key}=" .env | tail -n 1 || true)"
    line="${line#*=}"
    line="${line%\"}"
    line="${line#\"}"
    line="${line%\'}"
    line="${line#\'}"
    printf '%s' "$line"
}

YOUTUBE_API_KEY="$(read_env_value "YOUTUBE_API_KEY")"
YOUTUBE_CHANNEL_IDS="$(read_env_value "YOUTUBE_CHANNEL_IDS")"

missing=0

if [ -z "${YOUTUBE_API_KEY:-}" ] || [ "${YOUTUBE_API_KEY:-}" = "your_youtube_api_key_here" ]; then
    echo "Configuration error: YOUTUBE_API_KEY is not set in .env." >&2
    missing=1
fi

if [ -z "${YOUTUBE_CHANNEL_IDS:-}" ] || [ "${YOUTUBE_CHANNEL_IDS:-}" = "channel_id_1,channel_id_2" ]; then
    echo "Configuration error: YOUTUBE_CHANNEL_IDS is not set in .env." >&2
    echo "Use a comma-separated list, for example: YOUTUBE_CHANNEL_IDS=UCxxxx,UCyyyy" >&2
    missing=1
fi

if [ "$missing" -ne 0 ]; then
    echo "Edit .env, then run 'make run' again." >&2
    exit 1
fi
