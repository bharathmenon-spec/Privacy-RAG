#!/usr/bin/env bash
# One-time setup: install Python dependencies + the spaCy model.
set -e
cd "$(dirname "$0")/.."

echo "==> Installing Python dependencies ..."
pip install -r requirements.txt

echo "==> Downloading spaCy model (en_core_web_sm) ..."
python -m spacy download en_core_web_sm

echo ""
echo "Setup complete."
echo "  1. (optional) cp .env.example .env  and add your GEMINI_API_KEY"
echo "  2. start the API :  ./scripts/run_api.sh"
echo "  3. start the UI  :  ./scripts/run_ui.sh"
