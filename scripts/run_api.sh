#!/usr/bin/env bash
# Start the FastAPI backend (http://localhost:8000, docs at /docs).
set -e
cd "$(dirname "$0")/.."
exec uvicorn app.main:app --host 0.0.0.0 --port "${API_PORT:-8000}" --reload
