#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ ! -x "venv/bin/python" ]; then
    echo "Error: virtual environment is missing." >&2
    echo "Run 'make setup' first." >&2
    exit 1
fi

exec venv/bin/python -m src.app run --host 127.0.0.1 --port 5000
