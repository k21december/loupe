# Friday with a ChatGPT subscription (Codex CLI)

**Status: typed bench sessions only. The glasses do not work with Codex.** Not yet run with a signed-in Codex.

1. Make Friday's environment (`install_mac.sh` needs Claude Code, so do it by hand here):

       cd /path/to/friday
       python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

2. Install [Codex CLI](https://github.com/openai/codex) and run `codex login`. Choose **Sign in with ChatGPT**,
   not an API key: an [API key is billed at API rates](https://learn.chatgpt.com/docs/auth).
3. Add [`config.toml`](config.toml) to `~/.codex/config.toml` with your path.
4. Make a session folder, copy [`AGENTS.md`](AGENTS.md) into it, and run `codex` there.
   Attach a bench or meter photo with `codex -i photo.jpg`.

See [COSTS.md](../COSTS.md) for why the glasses need more work.
