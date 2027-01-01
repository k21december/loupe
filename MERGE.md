# Merging V2 with the email+text feature on your Mac

`tools/merge_into_mac.py` does this for you, with a backup and a rollback: see INSTALL_ON_MAC.md. By hand:

V2 is mostly new files (`friday-hw` and `friday-mail` are separate MCP servers). V1 files changed:
- `friday/server.py`: feed and status hooks (`set_status`, `feed`, the `tool` wrapper, `_retry_saves`) and one
  instruction line about sending.
- `visionclaude/CLAUDE.md` and `codex/AGENTS.md`: the "never send" line now allows a confirmed `friday-mail` send.
- `README.md`: a Loupe heading. `requirements.txt` is unchanged.

If your email feature edited the same lines, keep both, and make sure only one tool can send.

    cd ~/Projects/friday
    git status                      # commit your email+text work first
    git checkout -b friday-v2-merge
    git pull /path/to/unzipped/friday friday-v2
    python3 -m pytest -q            # use .venv/bin/python

If your folder is not a git clone of V1, copy the new files listed by `git diff --stat friday-v1 friday-v2`.
Then apply the V1 changes listed above by hand.
