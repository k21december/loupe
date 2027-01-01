#!/bin/bash
# Start Claude Code with the Loupe phone channel.
# Approval prompts stay on: only VisionClaude's reply tools are pre-approved
# (see session/.claude/settings.local.json, written by ./install_loupe.sh).
set -e
cd "$(dirname "$0")/session" 2>/dev/null || { echo "Run ./install_loupe.sh first."; exit 1; }
# caffeinate -i keeps the Mac from idle-sleeping while the session runs, so the
# glasses can still reach it when you're away from home (it stops when you quit).
exec caffeinate -i claude --dangerously-load-development-channels "server:visionclaude" "$@"
