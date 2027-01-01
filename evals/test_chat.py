"""The dashboard's chat: confirm before deleting, trash not delete, Undo for every change, and the claude -p plumbing.

No real Claude here: the tools are called directly and the headless run is a small stand-in script.
"""
import asyncio
import json
import sys
import threading
import urllib.request

import pytest

from friday import chat, store
from friday.dashboard import app, data, sample

NAME = sample.NAME


@pytest.fixture
def root(tmp_path):
    sample.load(tmp_path)
    return tmp_path


def tool(root, _tool, turn="t1", project=NAME, **args):
    out = asyncio.run(chat.build(root, project, turn).call_tool(_tool, args))
    out = getattr(out, "content", out)
    if isinstance(out, tuple):
        out = out[0]
    return json.loads(out[0].text)


def book_ids(root, name=NAME):
    return set(chat._rows_by_id(store.Project(root, name)))


def top(root, name=NAME):
    return chat.feed(root, root / name)[0]


def test_tools_offered(root):
    names = {t.name for t in asyncio.run(chat.build(root).list_tools())}
    assert {"stage_reading", "calculate", "propose_delete_project", "propose_remove", "design_pcb"} <= names
    assert "undo" not in names and not any("confirm_delete" in n or "send" in n for n in names)


def test_delete_waits_for_confirm_then_trashes_and_restores(root):
    tool(root, "propose_delete_project", name="sample board 8")
    assert (root / NAME).is_dir()
    action, = chat.pending(root)
    done = chat.confirm(root, action["id"])
    assert not (root / NAME).exists() and data.projects(root) == []
    assert list((root / ".trash").glob(f"*/{NAME}/{NAME}.xlsx"))
    assert chat.feed(root)[0]["undo"] == {"change": done["change"]}
    with pytest.raises(ValueError):
        chat.confirm(root, action["id"])
    chat.undo_change(root, done["change"])
    assert len(data.project(root, NAME)["readings"]) == 6


def test_cancel_changes_nothing(root):
    tool(root, "propose_delete_project", name=NAME)
    chat.cancel(root, chat.pending(root)[0]["id"])
    assert (root / NAME).is_dir() and not chat.pending(root)


def test_remove_rows_and_files_then_undo(root):
    out = tool(root, "propose_remove", ids=["v_a"], files=["photos/SAMPLE-board-b.jpg"])
    assert any("CALC1" in line for line in out["holds"])
    assert "V_A" in book_ids(root)
    done = chat.confirm(root, chat.pending(root)[0]["id"])
    assert "V_A" not in book_ids(root) and not (root / NAME / "photos" / "SAMPLE-board-b.jpg").exists()
    chat.undo_change(root, done["change"])
    assert "V_A" in book_ids(root) and (root / NAME / "photos" / "SAMPLE-board-b.jpg").is_file()
    logged = [e for e in chat.feed(root, root / NAME) if e.get("id") == "V_A"]
    assert len(logged) == 1 and logged[0]["undo"] and not logged[0]["removed"]
    chat.undo_row(store.Project(root, NAME), "Readings", "V_A")  # a restored row can be undone again
    assert "V_A" not in book_ids(root)


@pytest.mark.parametrize("bad", ["../state.json", "journal.jsonl", f"{NAME}.xlsx", "photos/../map.json", "/etc/passwd"])
def test_remove_refuses_other_files(root, bad):
    assert tool(root, "propose_remove", files=[bad])["error"]
    assert not chat.pending(root)


def test_reading_needs_a_yes_in_a_later_message(root):
    tool(root, "stage_reading", turn="a", board="8", name="pin 6", value=4.98, unit="V")
    assert tool(root, "confirm_reading", turn="a")["waiting_for_yes"]
    assert "V_pin6" not in book_ids(root)
    assert tool(root, "confirm_reading", turn="b")["id"] == "V_pin6"
    assert chat._rows_by_id(store.Project(root, NAME))["V_pin6"][1]["Source"] == "typed"
    assert {"sheet": "Readings", "id": "V_pin6"} in [e.get("undo") for e in chat.feed(root, root / NAME)]


def test_current_is_calculated_with_formula(root):
    out = tool(root, "calculate", formula="v/r", inputs={"v": "V_out.3", "r": "R2"})
    assert "1.6 V" in out["show_your_work"] and "343.3 µA" in out["show_your_work"]


def test_files_and_board_and_view_undo(root):
    base = root / NAME
    tool(root, "save_draft", filename="note.txt", text="hi")
    chat.undo_change(root, top(root)["undo"]["change"])
    assert not (base / "drafts" / "note.txt").exists() and list((root / ".trash").rglob("note.txt"))

    tool(root, "save_board", board="8", description="changed")
    chat.undo_change(root, top(root)["undo"]["change"])
    bench = chat.ChatBench(root)
    bench.project = store.Project(root, NAME)
    assert "divider" in bench._rows("Boards", "8")[0]["Description"]

    tool(root, "view", quantity="V")
    assert "Sort 1" in bench.project.load().sheetnames
    chat.undo_change(root, top(root)["undo"]["change"])
    assert "Sort 1" not in bench.project.load().sheetnames


def test_board_map_undo_and_order(root):
    base = root / NAME
    original = (base / "map.json").read_text()
    part = {"ref": "R9", "type": "resistor", "value": "1k", "confidence": 0.95, "pins": {"1": "A", "2": "B"}}
    tool(root, "save_board_map", components=[part])
    first = top(root)["undo"]["change"]
    tool(root, "save_board_map", components=[{**part, "ref": "R10"}])
    second = [e for e in chat.changes(base) if e["id"] != first][-1]["id"]
    with pytest.raises(ValueError, match="newer"):
        chat.undo_change(root, first)
    chat.undo_change(root, second)
    chat.undo_change(root, first)
    assert (base / "map.json").read_text() == original


def test_projects_are_never_created_by_a_typo(root):
    assert tool(root, "open_project", name="SAMPLE Bord")["error"]
    assert not (root / "SAMPLE Bord").exists()
    tool(root, "open_project", name="amp", create=True)
    assert "amp" in [p["name"] for p in data.projects(root)]
    chat.undo_change(root, chat.feed(root)[0]["undo"]["change"])
    assert not (root / "amp").exists()


def test_chat_leaves_the_glasses_session_alone(root):
    (root / "state.json").write_text(json.dumps({"project": "bench", "staged": {}}))
    tool(root, "stage_reading", board="8", name="x", value=1, unit="V")
    assert json.loads((root / "state.json").read_text()) == {"project": "bench", "staged": {}}


FAKE = """
import json, sys
prompt = sys.stdin.read()
def out(x): print(json.dumps(x), flush=True)
def delta(t): out({"type": "stream_event", "session_id": "s1", "event": {"type": "content_block_delta",
                   "delta": {"type": "text_delta", "text": t}}})
delta("Hang on, ")
out({"type": "user", "message": {"content": [{"type": "tool_result", "content": [
    {"type": "text", "text": json.dumps({"show_your_work": "v/r = 1 mA"})}]}]}})
delta("done.")
out({"type": "result", "is_error": False, "session_id": "s1"})
"""


@pytest.fixture
def fake(root, tmp_path, monkeypatch):
    script = tmp_path / "fake_claude.py"
    script.write_text(FAKE)
    seen = []

    def command(self, project, turn, session):
        seen.append(session)
        return [sys.executable, str(script)]

    monkeypatch.setattr(chat.Chat, "command", command)
    monkeypatch.setenv("LOUPE_CLAUDE", sys.executable)
    return seen


def test_send_streams_and_resumes(root, fake):
    talk = chat.Chat(root)
    events_ = list(talk.send("is the lithium pack ok", NAME))
    assert [e["type"] for e in events_] == ["hazard", "delta", "work", "delta", "done"]
    assert events_[0]["text"].startswith("HAZARD") and events_[-1]["text"] == "Hang on, done."
    list(talk.send("again", NAME))
    assert fake == [None, "s1"] and not talk.busy.locked()
    assert [m["role"] for m in chat.history(root)] == ["you", "friday", "you", "friday"]
    talk.reset()
    assert chat.history(root) == [] and list((root / ".chat").glob("history-*.jsonl"))


def test_the_real_command_has_no_builtin_tools(root, monkeypatch):
    monkeypatch.setenv("LOUPE_CLAUDE", "/bin/claude")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "nope")
    talk = chat.Chat(root)
    args = talk.command(NAME, "t", None)
    assert args[args.index("--tools") + 1] == "" and "--strict-mcp-config" in args
    assert args[args.index("--allowedTools") + 1] == "mcp__friday"
    assert args[args.index("--permission-mode") + 1] == "dontAsk"
    assert "ANTHROPIC_API_KEY" not in talk._environment()


def test_http_chat_and_confirm(root, fake):
    server = app.serve(root, "127.0.0.1", 0, "s", {"127.0.0.1"})
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"

    def post(path, body, headers={"X-Loupe": "1"}):
        request = urllib.request.Request(url + path, json.dumps(body).encode(), headers)
        with urllib.request.urlopen(request, timeout=20) as r:
            return r.read()

    try:
        lines = post("/api/chat?project=SAMPLE%20Board%208", {"message": "hi"}).splitlines()
        assert json.loads(lines[-1])["type"] == "done"
        tool(root, "propose_delete_project", name=NAME)
        action, = chat.pending(root)
        with pytest.raises(urllib.error.HTTPError):  # another site can't press the button
            post("/api/chat/confirm", {"id": action["id"]}, {})
        change = json.loads(post("/api/chat/confirm", {"id": action["id"]}))["change"]
        assert not (root / NAME).exists()
        post("/api/undo", {"change": change})
        assert (root / NAME).is_dir()
    finally:
        server.closing.set()
        server.shutdown()
        server.server_close()


def test_remove_sample_keeps_a_copy_and_undone_buttons_go(root):
    tool(root, "propose_delete_project", name=NAME)
    done = chat.confirm(root, chat.pending(root)[0]["id"])
    assert chat.Chat(root).view()["messages"][-1]["change"] == done["change"]
    chat.undo_change(root, done["change"])
    assert chat.Chat(root).view()["messages"][-1]["change"] is None
    sample.remove(root)
    assert list((root / ".trash").glob(f"*/{NAME}/{NAME}.xlsx"))
