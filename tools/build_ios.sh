#!/bin/bash
# Compile the phone app without signing it or needing an iPhone. Mac with Xcode only.
#   tools/build_ios.sh
set -euo pipefail

[ "$(uname)" = "Darwin" ] || { echo "ERROR: the phone app only builds on macOS." >&2; exit 1; }
command -v xcodegen >/dev/null || { echo "ERROR: xcodegen not found: brew install xcodegen" >&2; exit 1; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/ios"
xcodegen generate --quiet
xcodebuild -project Loupe.xcodeproj -scheme Loupe -destination "generic/platform=iOS" \
  -derivedDataPath "$ROOT/.build-ios" CODE_SIGNING_ALLOWED=NO build -quiet
echo "ok  the phone app compiles"
