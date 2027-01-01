#!/bin/bash
# One command for the Mac: Friday, the hardware design tools, the start button and the phone app. No sudo.
#   ./install_loupe.sh
# Safe to re-run. setup.sh does the Xcode, sign-in and phone steps and asks as it goes.
set -euo pipefail
if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then AMBER=$'\e[38;2;255;176;0m' PLAIN=$'\e[0m'; else AMBER="" PLAIN=""; fi

ROOT="$(cd "$(dirname "$0")" && pwd)"
fail() { echo "ERROR: $*" >&2; exit 1; }
[ "$(uname)" = "Darwin" ] || fail "this installer is for macOS."
[ "$(uname -m)" = "arm64" ] || fail "Loupe needs an Apple silicon Mac (M1 or newer). On one already? Turn off Rosetta for your terminal."
[ "$(id -u)" != "0" ] || fail "run this as yourself, not with sudo."
[ $# -eq 0 ] || fail "usage: ./install_loupe.sh (no arguments; the phone app is in this folder)"
command -v brew >/dev/null || fail "Homebrew not found: https://brew.sh"
[ -d /Applications/Xcode.app ] || fail "Xcode not found. Install it from the Mac App Store, open it once, then run this again."
command -v claude >/dev/null || fail "Claude Code not found. Install it (https://claude.com/claude-code), sign in, then run this again."
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1 ||
  fail "python3 is missing or older than 3.10. Run: brew install python, then run this again."

cat <<'EOF'
Plug in your iPhone (unlocked). Two things only you can do on it:
  1. Developer Mode: Settings > Privacy & Security > Developer Mode > on, then restart the phone.
     (The switch appears once the phone has been connected to Xcode.)
  2. Trust your profile, after the app is installed: Settings > General > VPN & Device Management >
     your Apple ID > Trust.
In Xcode, Settings > Accounts, sign in with your free Apple ID.
EOF
read -r -p "Press Enter to continue. " _

for f in poppler tmux openjdk@21; do brew list "$f" >/dev/null 2>&1 || brew install "$f"; done
# Homebrew's KiCad is version 10; Loupe is tested with 9.
[ -d /Applications/KiCad/KiCad.app ] || echo "!!  KiCad 9 not found, so circuit boards are off for now. To add it: INSTALL_ON_MAC.md, step 2"

JAR="$HOME/.config/loupe/freerouting.jar"
if [ ! -f "$JAR" ]; then
  mkdir -p "$(dirname "$JAR")"
  curl -fL -o "$JAR.part" https://github.com/freerouting/freerouting/releases/download/v2.0.1/freerouting-2.0.1.jar
  mv "$JAR.part" "$JAR"
fi

"$ROOT/setup.sh"
"$ROOT/install_mac.sh" --session "$ROOT"
# Laptop voice and webcam are extras: a failure here must not stop the install.
"$ROOT/.venv/bin/python" -m pip install --quiet --disable-pip-version-check -c "$ROOT/requirements.txt" \
  faster-whisper==1.2.1 sounddevice==0.5.6 pynput==1.8.2 ||
  echo "!!  laptop voice (friday.talk) not installed"
brew list imagesnap >/dev/null 2>&1 || brew install imagesnap || echo "!!  webcam capture not installed"

claude mcp remove friday-hw -s user >/dev/null 2>&1 || true
claude mcp add friday-hw -s user -e PYTHONPATH="$ROOT" -- "$ROOT/.venv/bin/python" -m friday.hw.tools >/dev/null
claude mcp remove friday-mail -s user >/dev/null 2>&1 || true
claude mcp add friday-mail -s user -e PYTHONPATH="$ROOT" -- "$ROOT/.venv/bin/python" -m friday.mail >/dev/null
"$ROOT/.venv/bin/python" -I - "$ROOT/session/.claude/settings.local.json" <<'PY'
import json, sys
from pathlib import Path
path = Path(sys.argv[1])
data = json.loads(path.read_text(encoding="utf-8"))
allow = data.setdefault("permissions", {}).setdefault("allow", [])
new = [a for a in ("mcp__friday-hw", "mcp__friday-mail__prepare_email") if a not in allow]
if new:  # send_email is left out on purpose: Claude Code asks before every send
    allow.extend(new)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PY
echo "${AMBER}ok${PLAIN}  Friday may design boards and draft emails without asking; sending an email still asks in the terminal"

"$ROOT/install_loupe_mac.sh"

# The dashboard, kept running on this Mac only (localhost). Phone access is opt-in: see DASHBOARD_GUIDE.md.
DASH="$HOME/Library/LaunchAgents/com.loupe.dashboard.plist"
"$ROOT/.venv/bin/python" -I - "$DASH" "$ROOT" "$HOME/Library/Logs/loupe-dashboard.log" <<'PY'
import plistlib, sys
plist, root, log = sys.argv[1:]
with open(plist, "wb") as f:
    plistlib.dump({"Label": "com.loupe.dashboard",
                   "ProgramArguments": [root + "/.venv/bin/python", "-m", "friday.dashboard"],
                   "WorkingDirectory": root, "RunAtLoad": True, "KeepAlive": True,
                   "StandardOutPath": log, "StandardErrorPath": log}, f)
PY
launchctl bootout "gui/$(id -u)" "$DASH" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$DASH"
echo "${AMBER}ok${PLAIN}  dashboard is running (address in ~/Library/Logs/loupe-dashboard.log)"
echo
echo "The phone app is re-signed every 6 days once it has been installed. By hand: tools/resign_phone_app.sh"
echo "To pair the phone, with the Loupe session running, open ${AMBER}http://localhost:8767/pair${PLAIN} on this Mac."
echo "Same code in the terminal: cd '$ROOT' && .venv/bin/python -m friday.pair"
cat <<'EOF'
Next:
  1. Meta AI app: Settings > App Info > tap the version 5 times > Developer Mode on for your glasses,
     then power-cycle the glasses.
  2. ./start.sh  (accept the development-channel prompt; allow "bun" incoming connections if macOS asks).
  3. Pair the phone with the QR page above, then in the app: Settings > Connect Glasses via Meta AI.
  4. Make the Shortcut: LOUPE.md.
EOF
