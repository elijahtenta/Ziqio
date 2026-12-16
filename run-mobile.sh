#!/bin/sh
# Starts Ziqio's app for Expo Go and leaves it running (dev server on port 8088).
#   ./run-mobile.sh            tunnel mode: opens from any network
#   ./run-mobile.sh --lan      same Wi-Fi as this Mac only
# The app needs the backend: start it first with ./run-backend.sh
# The address to open is printed in the log as "Waiting on https://…": in Expo Go use exp://<that host>.
cd "$(dirname "$0")/mobile" || exit 1
mkdir -p "$HOME/Library/Logs/expo-dev"
MODE="${1:---tunnel}"
if lsof -nP -iTCP:8088 -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Ziqio's app server is already running on port 8088."
  exit 0
fi
nohup npx expo start "$MODE" --port 8088 > "$HOME/Library/Logs/expo-dev/ziqio.log" 2>&1 < /dev/null &
echo "Ziqio's app server is starting (log: ~/Library/Logs/expo-dev/ziqio.log)"
