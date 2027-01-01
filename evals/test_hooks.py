"""The server's feed and status hooks, and the email tools' confirmation gate."""
import importlib
import json

import pytest

from friday import events


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("FRIDAY_HOME", str(tmp_path))
    import friday.server
    return importlib.reload(friday.server)


def feed(server):
    return events.lines(server.bench.project.dir / "feed.jsonl")


def test_heard_and_status(server):
    call = server.tool(server.bench.stage_reading)
    call("1", "Vout", 5, "V")
    assert [e["kind"] for e in feed(server)] == ["heard"]
    state = events.status(server.bench.root)
    assert state["friday"] == "idle" and state["glasses"] is None  # voice alone proves nothing about glasses


def test_mains_is_flagged(server):
    server.tool(server.bench.stage_reading)("1", "mains input", 120, "V")
    assert feed(server)[0]["kind"] == "flagged"


def test_feed_failure_does_not_break_the_tool(server, monkeypatch):
    def broken(*args, **kwargs):
        raise OSError("disk full")
    monkeypatch.setattr(events, "log", broken)
    monkeypatch.setattr(events, "set_status", broken)
    assert "say" in server.tool(server.bench.stage_reading)("1", "Vout", 5, "V")


def test_email_needs_his_yes(server, monkeypatch):
    from friday import mail
    sent = []
    monkeypatch.setattr(mail.export, "mac_mail", sent.append)
    server.tool(server.bench.calculate)("R1 + R2", {"R1": "1 kohm", "R2": "1 kohm"})
    (server.bench.root / "contacts.json").write_text(json.dumps({"Ryan Lee": "ryan@example.com"}))
    draft = mail.prepare("Ryan", ["calculations"])
    assert "ryan@example.com" in draft["say"] and not sent
    assert mail.send(draft["id"], "hold on")["sent"] is False and not sent
    assert mail.send(draft["id"], "yes, send it")["sent"] is True and len(sent) == 1
    assert "say" in mail.send(draft["id"], "yes") and len(sent) == 1  # one yes, one send
