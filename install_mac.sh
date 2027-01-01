#!/bin/bash
# Install Friday on a Mac: venv, dependencies, `claude mcp add friday`. Safe to re-run. No sudo.
#   ./install_mac.sh                                    Friday only
#   ./install_mac.sh --session "$PWD"                  also set up the glasses session (after ./setup.sh)
set -euo pipefail
if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then AMBER=$'\e[38;2;255;176;0m' PLAIN=$'\e[0m'; else AMBER="" PLAIN=""; fi

ROOT="$(cd "$(dirname "$0")" && pwd)"
VENV="$ROOT/.venv"
FORK=""

usage() { echo "Usage: ./install_mac.sh [--session /path/to/loupe]"; }
fail() { echo "ERROR: $*" >&2; exit 1; }

case "${1:-}" in
  "") ;;
  --session) [ $# -eq 2 ] || { usage >&2; exit 2; }; FORK="$2" ;;
  -h|--help) usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac

[ "$(uname)" = "Darwin" ] || fail "this installer is for macOS."
[ "$(id -u)" != "0" ] || fail "run this as yourself, not with sudo."
if [ -n "$FORK" ]; then
  [ -d "$FORK/session" ] || fail "$FORK/session does not exist. Run ./setup.sh (install_loupe.sh does) first."
  FORK="$(cd "$FORK" && pwd)"
fi

new_enough() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; }

PYTHON=""
for c in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
  if command -v "$c" >/dev/null 2>&1 && new_enough "$c"; then PYTHON="$(command -v "$c")"; break; fi
done
[ -n "$PYTHON" ] || fail "Python 3.10 or newer not found. Install it: brew install python"
echo "${AMBER}ok${PLAIN}  Python: $PYTHON"

POPPLER=1
if command -v pdftotext >/dev/null 2>&1; then
  echo "${AMBER}ok${PLAIN}  poppler"
else
  POPPLER=0
  echo "!!  poppler not found: datasheet search will not work until you run: brew install poppler"
fi

# A venv whose Python is gone or too old (e.g. after a Homebrew upgrade) is rebuilt.
if [ -e "$VENV" ] && ! new_enough "$VENV/bin/python"; then
  "$PYTHON" -m venv --clear "$VENV"
elif [ ! -e "$VENV" ]; then
  "$PYTHON" -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install --quiet --disable-pip-version-check -r "$ROOT/requirements.txt"
echo "${AMBER}ok${PLAIN}  dependencies in $VENV"

command -v claude >/dev/null 2>&1 || fail "Claude Code not found. Install it (https://claude.com/claude-code), then run this again."
# Replace any earlier entry, so re-running (or moving this folder) leaves exactly one, pointing here.
claude mcp remove friday -s user >/dev/null 2>&1 || true
claude mcp add friday -s user -e PYTHONPATH="$ROOT" -- "$VENV/bin/python" -m friday.server >/dev/null
echo "${AMBER}ok${PLAIN}  Claude Code: added MCP server 'friday'"

if [ -n "$FORK" ]; then
  SESSION="$FORK/session"
  # Settings first: if the file is unreadable we stop before touching anything in the session.
  "$VENV/bin/python" -I - "$SESSION/.claude/settings.local.json" <<'PY'
import json, sys
from pathlib import Path
path = Path(sys.argv[1])
try:
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    allow = data.setdefault("permissions", {}).setdefault("allow", [])
    assert isinstance(allow, list)
except (ValueError, AttributeError, AssertionError):
    sys.exit(f"ERROR: {path} is not the JSON I expected; left it alone. Fix it or re-run ./install_loupe.sh.")
if "mcp__friday" not in allow:
    allow.append("mcp__friday")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PY
  echo "${AMBER}ok${PLAIN}  glasses session may use Friday's tools without asking (\"mcp__friday\" in session/.claude/settings.local.json)"
  if [ -f "$SESSION/CLAUDE.md" ] && ! cmp -s "$ROOT/visionclaude/CLAUDE.md" "$SESSION/CLAUDE.md"; then
    BACKUP="$SESSION/CLAUDE.md.bak-$(date +%Y%m%d-%H%M%S)"
    cp "$SESSION/CLAUDE.md" "$BACKUP"
    echo "    previous session instructions saved as $BACKUP"
  fi
  cp "$ROOT/visionclaude/CLAUDE.md" "$SESSION/CLAUDE.md"
  echo "${AMBER}ok${PLAIN}  Friday instructions copied to session/CLAUDE.md"
fi

echo
echo "Next:"
echo "  1. Try it without glasses:  cd \"$ROOT\" && python3 -m friday.demo"
if [ -z "$FORK" ]; then
  echo "  2. For the glasses and phone app, run:  ./install_loupe.sh"
else
  echo "  2. Run ./start.sh, then type /mcp: 'friday' should be listed."
fi
[ "$POPPLER" = 1 ] || echo "  Also: brew install poppler"
