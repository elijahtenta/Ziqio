#!/bin/sh
# Builds Ziqio's app for the iOS Simulator, installs it and opens it.
#   ./run-app.sh                 iPhone 16 Plus, the default
#   ./run-app.sh "iPhone 16e"    another simulator, by name or id
# The app needs the backend: start it first with ./run-backend.sh
set -e
cd "$(dirname "$0")/app"
. "$HOME/.cargo/env"
DEVICE="${1:-iPhone 16 Plus}"
dx build --ios
xcrun simctl boot "$DEVICE" 2>/dev/null || true
# Show the simulator's window. In current Xcode that is Device Hub; older ones have Simulator.
open "$(xcode-select -p)/../Applications/DeviceHub.app" 2>/dev/null || open -a Simulator 2>/dev/null || true
xcrun simctl terminate "$DEVICE" com.ziqio.app 2>/dev/null || true
xcrun simctl install "$DEVICE" target/dx/ziqio/debug/ios/Ziqio.app
xcrun simctl launch "$DEVICE" com.ziqio.app
