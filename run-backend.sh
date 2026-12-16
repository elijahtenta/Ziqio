#!/bin/sh
# Starts Ziqio's backend on this Mac (127.0.0.1:8787) and leaves it running.
# Log: ~/Library/Logs/ziqio/backend.log    Stop: pkill -f "ziqio_backend.app:app"
cd "$(dirname "$0")" || exit 1
mkdir -p "$HOME/Library/Logs/ziqio"
if lsof -nP -iTCP:8787 -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Ziqio backend is already running on port 8787."
  exit 0
fi
nohup .venv/bin/python -m uvicorn ziqio_backend.app:app --host 127.0.0.1 --port 8787 \
  > "$HOME/Library/Logs/ziqio/backend.log" 2>&1 < /dev/null &
echo "Ziqio backend started on http://127.0.0.1:8787 (log: ~/Library/Logs/ziqio/backend.log)"
