from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_agents_md_mirrors_claude_md():
    claude = (ROOT / "visionclaude" / "CLAUDE.md").read_text(encoding="utf-8")
    assert (ROOT / "codex" / "AGENTS.md").read_text(encoding="utf-8").endswith(claude)
