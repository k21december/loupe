"""install_mac.sh against stub `uname`, `claude` and venv Python, in a copy of the repo (no network)."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def script(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)


@pytest.fixture
def mac(tmp_path):
    repo = tmp_path / "my friday"          # a space in the path
    (repo / "visionclaude").mkdir(parents=True)
    for name in ("install_mac.sh", "requirements.txt", "visionclaude/CLAUDE.md"):
        shutil.copy2(ROOT / name, repo / name)
    # A venv that skips pip but runs everything else with this Python.
    script(repo / ".venv/bin/python", f'[ "$2" = pip ] && exit 0\nexec "{sys.executable}" "$@"\n')
    bin_ = tmp_path / "bin"
    script(bin_ / "uname", "echo Darwin\n")
    script(bin_ / "claude", 'echo "$@" >> "$CLAUDE_LOG"\n')
    script(bin_ / "python3", f'exec "{sys.executable}" "$@"\n')
    fork = tmp_path / "vision claude"
    (fork / "session/.claude").mkdir(parents=True)
    env = {**os.environ, "PATH": f"{bin_}:/usr/bin:/bin", "CLAUDE_LOG": str(tmp_path / "claude.log")}

    def install(*args):
        return subprocess.run(["bash", str(repo / "install_mac.sh"), *args], env=env, capture_output=True, text=True)

    return repo, fork, tmp_path / "claude.log", install


def test_registers_friday_and_is_idempotent(mac):
    repo, fork, log, install = mac
    settings = fork / "session/.claude/settings.local.json"
    settings.write_text(json.dumps({"permissions": {"allow": ["mcp__visionclaude__reply"]}}))
    (fork / "session/CLAUDE.md").write_text("stock template")
    for _ in range(2):
        done = install("--session", str(fork))
        assert done.returncode == 0, done.stdout + done.stderr
    assert json.loads(settings.read_text())["permissions"]["allow"] == ["mcp__visionclaude__reply", "mcp__friday"]
    assert (fork / "session/CLAUDE.md").read_text() == (repo / "visionclaude/CLAUDE.md").read_text()
    backups = list((fork / "session").glob("CLAUDE.md.bak-*"))
    assert [b.read_text() for b in backups] == ["stock template"]
    calls = log.read_text().splitlines()
    assert calls[:2] == calls[2:]
    assert calls[1] == (f"mcp add friday -s user -e PYTHONPATH={repo} -- {repo}/.venv/bin/python -m friday.server")


def test_without_session_touches_no_session(mac):
    _, fork, _, install = mac
    done = install()
    assert done.returncode == 0, done.stderr
    assert not list((fork / "session/.claude").iterdir())


def test_bad_settings_file_is_left_alone(mac):
    _, fork, _, install = mac
    settings = fork / "session/.claude/settings.local.json"
    settings.write_text("{not json")
    done = install("--session", str(fork))
    assert done.returncode != 0 and settings.read_text() == "{not json"
    assert not (fork / "session/CLAUDE.md").exists()


def test_session_needs_setup_sh_first(mac, tmp_path):
    *_, log, install = mac
    done = install("--session", str(tmp_path / "nowhere"))
    assert done.returncode != 0 and "setup.sh" in done.stderr
    assert not log.exists()
