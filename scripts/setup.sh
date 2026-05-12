#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is required but was not found on PATH." >&2
    echo "Install Python 3, then run: make setup" >&2
    exit 1
fi

if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
else
    echo "Using existing virtual environment."
fi

echo "Installing dependencies..."
venv/bin/python -m pip install -r requirements.txt

if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "Created .env from .env.example."
else
    echo "Keeping existing .env."
fi

echo "Initializing database..."
venv/bin/python -m src.cli init-db

cat <<'MSG'

Setup complete.

Next step:
  1. Start the app with:
     make run
  2. Open http://localhost:5000 and complete setup in the browser.

You can also run tests with:
  make test
MSG
