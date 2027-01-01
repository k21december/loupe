import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from friday import launcher


@pytest.fixture
def fake(monkeypatch, tmp_path):
    """No real tmux or Claude: record what would have been run."""
    calls, state = [], {"up": False, "running": False}

    def tmux(*args):
        calls.append(args)
        if args[0] == "new-session":
            state["running"] = True
        return SimpleNamespace(returncode=0 if args[0] != "has-session" or state["running"] else 1)

    monkeypatch.setattr(launcher, "tmux", tmux)
    monkeypatch.setattr(launcher, "channel_up", lambda: state["up"])
    (tmp_path / "start.sh").write_text("#!/bin/sh\n")
    server = ThreadingHTTPServer(("127.0.0.1", 0), launcher.make_handler(str(tmp_path), "s3cret"))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield SimpleNamespace(url=f"http://127.0.0.1:{server.server_port}", calls=calls, state=state)
    server.shutdown()


def call(url, method="POST", token="s3cret", body=None):
    request = urllib.request.Request(url, data=body, method=method, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(request, timeout=5) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def starts(fake):
    return [c for c in fake.calls if c[0] == "new-session"]


def test_wrong_token_runs_nothing(fake):
    assert call(fake.url + "/start", token="guess")[0] == 401
    assert fake.calls == []


def test_start_runs_only_start_sh_and_only_once(fake):
    call(fake.url + "/start", body=b'{"command": "something else"}')
    call(fake.url + "/start")
    assert len(starts(fake)) == 1
    assert starts(fake)[0][-1].endswith("start.sh")


def test_status_ready(fake):
    fake.state["up"] = True
    assert call(fake.url + "/status", "GET") == (200, {"ready": True, "say": "Loupe is ready."})


def test_get_does_not_start(fake):
    assert call(fake.url + "/start", "GET")[0] == 404
    assert starts(fake) == []


def test_token_is_private(monkeypatch, tmp_path):
    monkeypatch.setenv("LOUPE_CONFIG", str(tmp_path / "c"))
    first = launcher.token()
    assert len(first) >= 32 and launcher.token() == first
    assert (tmp_path / "c" / "token").stat().st_mode & 0o777 == 0o600
