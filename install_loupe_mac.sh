#!/bin/bash
# Keep Loupe's start button running on your Mac (a per-user launchd agent). No sudo.
#   ./install_loupe_mac.sh
#   ./install_loupe_mac.sh --remove
set -euo pipefail
if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then AMBER=$'\e[38;2;255;176;0m' PLAIN=$'\e[0m'; else AMBER="" PLAIN=""; fi

ROOT="$(cd "$(dirname "$0")" && pwd)"
PLIST="$HOME/Library/LaunchAgents/com.loupe.start.plist"
fail() { echo "ERROR: $*" >&2; exit 1; }

[ "$(uname)" = "Darwin" ] || fail "this installer is for macOS."
[ "$(id -u)" != "0" ] || fail "run this as yourself, not with sudo."

if [ "${1:-}" = "--remove" ]; then
  launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
  [ -f "$PLIST" ] && mv "$PLIST" "$PLIST.off"
  echo "${AMBER}ok${PLAIN}  start button turned off"
  exit 0
fi

[ $# -eq 0 ] || fail "usage: ./install_loupe_mac.sh [--remove]"
FORK="$ROOT"
[ -x "$ROOT/.venv/bin/python" ] || fail "run ./install_mac.sh first."
command -v tmux >/dev/null || fail "tmux not found: brew install tmux"
command -v claude >/dev/null || fail "Claude Code not found."

mkdir -p "$(dirname "$PLIST")" "$HOME/Library/Logs"
# plistlib does the XML escaping, so odd characters in a path can't break the file.
"$ROOT/.venv/bin/python" -I - "$PLIST" "$ROOT" "$FORK" "$PATH" "$HOME/Library/Logs/loupe.log" <<'PY'
import plistlib, sys
plist, root, fork, path, log = sys.argv[1:]
with open(plist, "wb") as f:
    plistlib.dump({"Label": "com.loupe.start",
                   "ProgramArguments": [root + "/.venv/bin/python", "-m", "friday.launcher"],
                   "WorkingDirectory": root,
                   "EnvironmentVariables": {"LOUPE_FORK": fork, "PATH": path},
                   "RunAtLoad": True, "KeepAlive": True,
                   "StandardOutPath": log, "StandardErrorPath": log}, f)
PY
launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
(cd "$ROOT" && "$ROOT/.venv/bin/python" -c 'from friday import launcher; launcher.token()')
echo "${AMBER}ok${PLAIN}  start button is running (port 8766, this Mac and Tailscale only)"
echo "    Your token for the iPhone Shortcut is in ~/.config/loupe/token"
echo "    Next: LOUPE.md, 'The Shortcut'."
