#!/bin/bash
# Start the Quran video review dashboard
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

# Create venv if needed
if [ ! -d "venv" ]; then
  echo "Setting up Python environment..."
  python3 -m venv venv
  venv/bin/pip install -q -r requirements.txt
  echo "Done."
fi

# Check for ANTHROPIC_API_KEY
if ! grep -q "ANTHROPIC_API_KEY=sk-" .env 2>/dev/null; then
  echo ""
  echo "⚠️  Add your ANTHROPIC_API_KEY to .env before running."
  echo "   Get one at: https://console.anthropic.com"
  echo ""
fi

echo ""
echo "Starting review dashboard..."
PORT=3007
echo "Open http://localhost:$PORT in your browser"
echo ""
venv/bin/uvicorn server:app --host 127.0.0.1 --port "$PORT" --reload
