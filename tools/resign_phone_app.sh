#!/bin/bash
# A free Apple ID build stops opening after 7 days. This rebuilds and reinstalls it.
#   tools/resign_phone_app.sh              now
#   tools/resign_phone_app.sh --every 6    now, then every 6 days (launchd)
#   tools/resign_phone_app.sh --schedule   only set up the 6-day repeat
# Needs the iPhone reachable (cable, or Xcode's "Connect via network" on the same Wi-Fi) and unlocked.
set -euo pipefail

[ "$(uname)" = "Darwin" ] || { echo "ERROR: macOS only." >&2; exit 1; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
case "${1:-}" in ""|--every|--schedule) ;; *) echo "usage: $0 [--every DAYS | --schedule]" >&2; exit 2 ;; esac
[ -d "$ROOT/ios/Loupe.xcodeproj" ] || { echo "ERROR: run ./install_loupe.sh first." >&2; exit 1; }
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"

notify() { osascript -e "display notification \"$1\" with title \"Loupe\"" >/dev/null 2>&1 || true; }
trap 'notify "Phone app re-sign failed. Plug in the iPhone and run it again."' ERR

if [ "${1:-}" != "--schedule" ]; then
  DEVICE="$(xcrun devicectl list devices 2>/dev/null | awk '/physical/ && /connected|available/ {for (i=1;i<=NF;i++) if ($i ~ /^[0-9A-F]{8}-[0-9A-F]{16}$|^[0-9A-F-]{25,}$/) {print $i; exit}}')"
  [ -n "$DEVICE" ] || { echo "ERROR: no iPhone found." >&2; false; }
  BUILD="$ROOT/.build-ios"
  (cd "$ROOT/ios" && xcodebuild -project Loupe.xcodeproj -scheme Loupe \
      -destination "id=$DEVICE" -derivedDataPath "$BUILD" -allowProvisioningUpdates build -quiet)
  xcrun devicectl device install app --device "$DEVICE" "$BUILD/Build/Products/Debug-iphoneos/Loupe.app" >/dev/null
  echo "ok  reinstalled on your iPhone"
fi

if [ -n "${1:-}" ]; then
  PLIST="$HOME/Library/LaunchAgents/com.loupe.resign.plist"
  mkdir -p "$(dirname "$PLIST")"
  /usr/bin/python3 -I - "$PLIST" "$SELF" "$((${2:-6} * 86400))" "$PATH" "$HOME/Library/Logs/loupe-resign.log" <<'PY'
import plistlib, sys
plist, script, seconds, path, log = sys.argv[1:]
with open(plist, "wb") as f:
    plistlib.dump({"Label": "com.loupe.resign", "ProgramArguments": [script],
                   "StartInterval": int(seconds), "EnvironmentVariables": {"PATH": path},
                   "StandardOutPath": log, "StandardErrorPath": log}, f)
PY
  launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
  echo "ok  will repeat every ${2:-6} days while you are logged in"
fi
