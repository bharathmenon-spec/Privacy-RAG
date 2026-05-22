#!/usr/bin/env bash
# Start the Streamlit demo UI (http://localhost:8501).
# The FastAPI backend must already be running.
set -e
cd "$(dirname "$0")/.."
exec streamlit run app/ui/streamlit_app.py
