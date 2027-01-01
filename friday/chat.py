"""Typed chat with Friday: the dashboard's panel, answered by the user's own Claude Code, headless.

Two halves live here:
- Chat: the dashboard runs `claude -p` once per message and streams the reply. No built-in tools (no shell,
  no file writes, no web): only the tools below.
- `python -m friday.chat`: the MCP server that run talks to. It is Friday's own Bench and hardware tools,
  plus two that can only *ask* to delete. Deleting happens when he presses Confirm, in the dashboard process,
  and it moves things to <Friday folder>/.trash. Nothing is hard-deleted.

Every change gets a line in the live feed with Undo. Logged rows come from the store's journal; everything else
(drafts, boards, maps, designs, removals) is recorded in chat_changes.jsonl.
"""
import contextlib
import functools
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from . import calc, events, highres, labels, store
from .bench import Bench, hazard

SERVER = "friday"
CHANGES = "chat_changes.jsonl"
TRASH = ".trash"
TURN_SECONDS = 900
BENCH_TOOLS = ("save_board", "recall", "stage_reading", "confirm_reading", "cancel_reading", "rename_entry", "calculate",
               "average_last", "view", "diagnose", "add_part", "add_note", "save_draft", "make_report",
               "datasheet_search")  # not "undo": removing data here always goes through the Confirm button
FILE_TOOLS = ("save_draft", "make_report", "export_project")
MADE_IN = ("drafts", "exports")
REMOVABLE = ("photos", "drafts", "exports", "schematics", "datasheets", "pcb", "hardware")

TYPED = """
This conversation is typed, in the chat panel of the Loupe dashboard on his computer. He reads your replies; nothing is
spoken and there is no `reply` tool. Same Friday, same rules. Keep it short: usually one to three sentences, plain text,
no headings or tables.

- Every number you work out comes from calculate, average_last or diagnose, and you show the formula and the readings
  it used. If a value you need isn't logged or told to you, ask for it. Never fill one in.
- Mains, high voltage (50 V or more), lithium packs, large capacitors: the hazard is your first sentence.
- Logging a reading: stage_reading, ask him to confirm, and only call confirm_reading after he answers yes in a later
  message. Parts and notes he asks for can be added straight away; he can Undo them in the live feed.
- The message starts with the project open in the dashboard. If he names a different one, call open_project first. If no
  project matches the name, say so and ask. Only create a project (create=true) when he asks for a new one.
  If he didn't say which board, pass an empty board for parts and notes; ask for it when logging a reading.
- You can rename entries. When he wants one renamed or relabeled ("call R5 I1"), call rename_entry; never say entry
  numbers can't be changed.
- Deleting a project or removing data: call propose_delete_project or propose_remove. That only puts a Confirm button
  in the chat. Say what will move to the trash and that he has to press Confirm. Never say it is done before then.
  A typed "yes" is not a confirmation; point him to the button.
- You cannot send email or messages from this chat, run commands, or browse. Say so if asked.
"""


def _root(root=None):
    return Path(root or os.environ.get("FRIDAY_HOME", "~/Friday")).expanduser()


def chat_dir(root):
    path = Path(root) / ".chat"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _read(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(path, value):
    tmp = Path(f"{path}.{uuid.uuid4().hex[:6]}.tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, default=str), encoding="utf-8")
    os.replace(tmp, path)


def _append(path, record):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def existing_project(root, name):
    """The folder of a project that exists, matched without regard to case. Never creates one."""
    from .dashboard import data
    wanted = " ".join(str(name).split()).lower()
    for item in data.projects(root):
        if item["name"].lower() == wanted:
            return data.project_dir(root, item["name"])
    names = ", ".join(p["name"] for p in data.projects(root)) or "none yet"
    raise ValueError(f"there is no project called '{name}'. Projects: {names}")


# The change log and Undo

def record(where, text, undo, kind="changed"):
    """One line in the feed. `where` is a project folder, or the Friday folder for whole-project changes."""
    entry = {"id": uuid.uuid4().hex[:12], "time": store.now(), "kind": kind, "text": text, "undo": undo}
    _append(Path(where) / CHANGES, entry)
    return entry["id"]


def changes(where):
    """Feed entries from one chat_changes.jsonl, oldest first."""
    lines = events.lines(Path(where) / CHANGES)
    undone = {e["undone"] for e in lines if "undone" in e}
    return [{"time": e.get("time", ""), "kind": e.get("kind", "changed"), "text": e.get("text", ""),
             "id": e["id"], "removed": e["id"] in undone,
             "undo": None if e["id"] in undone or not e.get("undo") else {"change": e["id"]}}
            for e in lines if "id" in e]


def live_rows(project_dir):
    """(sheet, id) -> is it in the data now, going by the journal in order (a row can be removed and restored)."""
    live = {}
    for op in events.lines(Path(project_dir) / "journal.jsonl"):
        sheet, kind = op.get("sheet"), op.get("type")
        if kind in ("add", "batch"):
            for row in op.get("rows") or [op.get("row") or {}]:
                live[(sheet, row.get("ID"))] = True
        elif kind == "undo":
            for item_id in op.get("ids", [op.get("id")]):
                live[(sheet, item_id)] = False
    return live


def feed(root, project_dir=None, limit=100):
    """The dashboard's live feed, newest first: Friday's own entries plus the changes made from chat."""
    out = changes(root)
    if project_dir:
        live, seen = live_rows(project_dir), set()
        for entry in events.feed(project_dir, limit=10**9):  # newest first: a restored row's last add wins
            if entry["kind"] == "logged":
                sheet = store.sheet_of(entry["id"])
                if (sheet, entry["id"]) in seen:
                    continue
                seen.add((sheet, entry["id"]))
                there = live.get((sheet, entry["id"]), False)
                entry = {**entry, "removed": not there,
                         "undo": {"sheet": sheet, "id": entry["id"]} if there else None}
            out.append(entry)
        out += changes(project_dir)
    out.sort(key=lambda e: str(e.get("time", "")))
    return out[::-1][:limit]


def undo_row(project, sheet, item_id):
    if sheet not in events.UNDOABLE or not live_rows(project.dir).get((sheet, item_id)):
        raise ValueError("that entry is already gone")
    project.submit({"type": "undo", "sheet": sheet, "ids": [item_id]})


def _trash_folder(root, label):
    path = Path(root) / TRASH / f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}-{label}"
    path.mkdir(parents=True)
    return path


def _inside(base, rel):
    """A path inside a project folder, with no links or '..' on the way."""
    path = Path(base) / rel
    if Path(rel).is_absolute() or ".." in Path(rel).parts or not path.resolve().is_relative_to(Path(base).resolve()):
        raise ValueError(f"{rel} is outside the project")
    return path


def _move(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise ValueError(f"{target.name} already exists, so I left both alone")
    shutil.move(str(source), str(target))


def undo_change(root, change_id):
    """Reverse one chat change. Whatever it replaces goes to the trash, not away."""
    root = Path(root)
    wheres = [root, *(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))]
    for where in wheres:
        lines = events.lines(where / CHANGES)
        undone = {e["undone"] for e in lines if "undone" in e}
        for i, entry in enumerate(lines):
            if entry.get("id") != change_id:
                continue
            if change_id in undone or not entry.get("undo"):
                raise ValueError("that change is already undone")
            todo = entry["undo"]
            if any(e.get("undo") and e.get("id") not in undone and e["undo"].get("target")
                   and e["undo"].get("target") == todo.get("target") for e in lines[i + 1:]):
                raise ValueError("there's a newer change to the same thing; undo that one first")
            _reverse(root, where, todo)
            _append(where / CHANGES, {"undone": change_id, "time": store.now()})
            return entry["text"]
    raise ValueError("I can't find that change any more")


def _reverse(root, where, todo):
    kind = todo["type"]
    if kind == "trashed_project":
        _move(root / TRASH / todo["trash"], root / todo["name"])
    elif kind == "rows":
        project = store.Project(root, where.name)
        live = live_rows(where)
        for item in todo["rows"]:
            if not live.get((item["sheet"], item["row"]["ID"])):
                project.submit({"type": "add", "sheet": item["sheet"], "row": item["row"]})
        for item in todo["files"]:
            _move(root / TRASH / item["trash"], _inside(where, item["path"]))
    elif kind == "new_files":
        bin_dir = _trash_folder(root, "undone")
        for rel in todo["files"]:
            path = _inside(where, rel)
            if path.is_file():
                _move(path, bin_dir / rel)
    elif kind == "board":
        project = store.Project(root, where.name)
        project.submit({"type": "undo", "sheet": "Boards", "ids": [todo["board"]]})
        if todo["before"]:
            project.submit({"type": "board", "row": todo["before"]})
    elif kind == "view":
        _drop_sheet(store.Project(root, where.name), todo["title"])
    elif kind == "map":
        path = where / "map.json"
        if path.exists():
            shutil.copy2(path, _trash_folder(root, "undone") / "map.json")
        if todo["before"] is None:
            path.unlink(missing_ok=True)  # the copy just made is the backup
        else:
            path.write_text(todo["before"], encoding="utf-8")
    elif kind == "design":
        bin_dir = _trash_folder(root, "undone")
        for name in todo["changed"]:
            current = _inside(where, f"hardware/{name}")
            if current.exists():
                _move(current, bin_dir / name)
            previous = root / TRASH / todo["before"] / name
            if previous.exists():
                shutil.copytree(previous, current)
    elif kind == "new_project":
        base = root / todo["name"]
        if any(live_rows(base).values()):
            raise ValueError("that project has data in it now; ask me to delete it instead")
        _move(base, _trash_folder(root, "undone") / todo["name"])
    else:
        raise ValueError("that can't be undone")


def _drop_sheet(project, title):
    """Remove a sort or chart sheet Friday made, keeping a backup of the workbook."""
    import openpyxl
    project.flush()
    with project.guard():
        if project.pending() or project.open_elsewhere() or store.lossy_content(project.path):
            raise ValueError("close the workbook first, then Undo again")
        book = openpyxl.load_workbook(project.path)
        if title not in book.sheetnames:
            return
        project.backups.mkdir(exist_ok=True)
        shutil.copy2(project.path, project.backups / f"{project.name}-{time.strftime('%Y%m%d-%H%M%S')}-view.xlsx")
        del book[title]
        tmp = project.dir / f".{project.name}.tmp.xlsx"
        book.save(tmp)
        os.replace(tmp, project.path)


# Deleting: asked for by the model, done only by his click

def pending(root):
    return list(_read(chat_dir(root) / "pending.json", {}).values())


def _hold(root, action):
    path = chat_dir(root) / "pending.json"
    held = _read(path, {})
    action = {"id": uuid.uuid4().hex[:12], "time": store.now(), **action}
    held = {k: v for k, v in held.items()  # asking again replaces the earlier button
            if (v["kind"], v["project"]) != (action["kind"], action["project"])}
    held[action["id"]] = action
    _write(path, held)
    return action


def _rows_by_id(project):
    """ID -> (sheet, the row as it is in the workbook now, without the computed columns)."""
    book, out = project.load(), {}
    for sheet in events.UNDOABLE:
        if sheet not in book.sheetnames:
            continue
        for _, row in store.rows(book[sheet]):
            keep = {k: v for k, v in row.items()
                    if k in store.SHEETS[sheet] and k not in ("SI value", "SI unit", "Result")}
            out[str(row["ID"])] = (sheet, keep)
    return out


def propose_project(root, name):
    base = existing_project(root, name)
    live = [key for key, there in live_rows(base).items() if there]
    def count(sheet, word):
        n = sum(s == sheet for s, _ in live)
        return f"{n} {word}{'' if n == 1 else 's'}"

    photos = len([p for p in (base / "photos").glob("*") if p.is_file()])
    return _hold(root, {"kind": "project", "project": base.name, "title": f"Delete project {base.name}",
                        "details": [count("Readings", "reading"), count("Calculations", "calculation"),
                                    count("Parts", "part"), count("Notes", "note"),
                                    f"{photos} photo{'' if photos == 1 else 's'}"]})


def propose_remove(root, name, ids=(), files=()):
    base = existing_project(root, name)
    project = store.Project(root, base.name)
    rows = _rows_by_id(project)
    ids, files = [labels.canonical(i, rows) for i in ids or []], [str(f) for f in files or []]
    if not ids and not files:
        raise ValueError("tell me which entry IDs or files")
    details = []
    for item_id in ids:
        if item_id not in rows:
            raise ValueError(f"there is no {item_id} in {base.name}")
        sheet, row = rows[item_id]
        details.append(f"{item_id}: {events._describe(sheet, row)}")
    for rel in files:
        path = _inside(base, rel)
        if Path(rel).parts[0] not in REMOVABLE or path.is_symlink() or not path.is_file():
            raise ValueError(f"I can't remove {rel}")
        details.append(rel)
    for item_id, (sheet, row) in rows.items():
        if sheet == "Calculations" and item_id not in ids:
            used = [i for i in ids if f'"{i}"' in str(row.get("Inputs"))]
            if used:
                details.append(f"Heads up: {item_id} uses {', '.join(used)} and will stop computing.")
    return _hold(root, {"kind": "remove", "project": base.name, "ids": ids, "files": files,
                        "title": f"Remove from {base.name}", "details": details})


def cancel(root, action_id):
    path = chat_dir(root) / "pending.json"
    held = _read(path, {})
    action = held.pop(action_id, None)
    if not action:
        raise ValueError("that button is no longer active")
    _write(path, held)
    text = f"Cancelled: {action['title']}. Nothing changed."
    say(root, "note", text)
    return {"text": text}


def confirm(root, action_id):
    """He pressed Confirm. Move the data to the trash and add an Undo line to the feed."""
    root = Path(root)
    path = chat_dir(root) / "pending.json"
    held = _read(path, {})
    action = held.pop(action_id, None)
    if not action:
        raise ValueError("that button is no longer active")
    _write(path, held)  # one click, one go
    base = existing_project(root, action["project"])
    if action["kind"] == "project":
        folder = _trash_folder(root, base.name)
        _move(base, folder / base.name)
        where = (folder / base.name).relative_to(root / TRASH).as_posix()
        change = record(root, f"Project {base.name} moved to the trash",
                        {"type": "trashed_project", "name": base.name, "trash": where}, kind="trashed")
        for state_file in (root / "state.json", chat_dir(root) / "state.json"):
            state = _read(state_file, {})
            if state.get("project") == base.name:  # or the next tool call would make it again, empty
                _write(state_file, {**state, "project": "bench", "staged": {}, "batch": None})
        text = f"Moved project {base.name} to the trash ({folder.relative_to(root)})."
    else:
        project = store.Project(root, base.name)
        rows = _rows_by_id(project)
        missing = [i for i in action["ids"] if i not in rows]
        missing += [f for f in action["files"] if not _inside(base, f).is_file()]
        if missing:
            raise ValueError(f"{', '.join(missing)} already gone; ask me again")
        folder = _trash_folder(root, base.name)
        taken = [{"sheet": rows[i][0], "row": rows[i][1]} for i in action["ids"]]
        _write(folder / "removed-rows.json", taken)
        moved = []
        for rel in action["files"]:
            _move(_inside(base, rel), folder / rel)
            moved.append({"path": rel, "trash": (folder / rel).relative_to(root / TRASH).as_posix()})
        for sheet in dict.fromkeys(t["sheet"] for t in taken):
            project.submit({"type": "undo", "sheet": sheet,
                            "ids": [t["row"]["ID"] for t in taken if t["sheet"] == sheet]})
        what = ", ".join(action["ids"] + action["files"])
        change = record(base, f"Removed {what} (kept in the trash)",
                        {"type": "rows", "rows": taken, "files": moved}, kind="trashed")
        text = f"Removed {what} from {base.name}. A copy is in {folder.relative_to(root)}."
    say(root, "note", text, change=change)
    return {"text": text, "change": change}


# The conversation

def say(root, role, text, **extra):
    _append(chat_dir(root) / "history.jsonl", {"role": role, "text": text, "time": store.now(), **extra})


def history(root, limit=200):
    return events.lines(chat_dir(root) / "history.jsonl")[-limit:]


def find_claude():
    found = os.environ.get("LOUPE_CLAUDE") or shutil.which("claude")
    if not found:  # launchd starts the dashboard with a short PATH
        for path in (Path.home() / ".local/bin/claude", Path("/opt/homebrew/bin/claude"),
                     Path("/usr/local/bin/claude")):
            if path.is_file():
                return str(path)
    return found


class Chat:
    """One conversation per Friday folder, one message at a time."""

    def __init__(self, root, voice=False):
        self.voice = voice  # laptop voice mode: delete by a spoken yes, guided wiring, drawing
        self.root = Path(root).resolve()
        self.busy = threading.Lock()
        self.process = None

    def view(self):
        undone = {e["undone"] for where in (self.root, *self.root.glob("*"))
                  for e in events.lines(where / CHANGES) if "undone" in e}
        messages = [{**m, "change": None} if m.get("change") in undone else m for m in history(self.root)]
        return {"messages": messages, "pending": pending(self.root), "busy": self.busy.locked(),
                "ready": bool(find_claude())}

    def reset(self):
        """Start a new conversation. The old one is renamed, not deleted."""
        if self.busy.locked():
            raise ValueError("Friday is still answering")
        folder = chat_dir(self.root)
        path = folder / "history.jsonl"
        if path.exists():
            os.replace(path, folder / f"history-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}.jsonl")
        for name in ("session.json", "pending.json"):
            _write(folder / name, {})
        state = _read(folder / "state.json", {})
        _write(folder / "state.json", {**state, "staged": {}, "batch": None})

    def stop(self):
        process = self.process
        if process and process.poll() is None:
            process.terminate()

    def command(self, project, turn, session):
        env = {"FRIDAY_HOME": str(self.root), "LOUPE_CHAT_PROJECT": project or "", "LOUPE_CHAT_TURN": turn,
               "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
        if self.voice:
            env["LOUPE_VOICE"] = "1"
        config = {"mcpServers": {SERVER: {"command": sys.executable, "args": ["-m", "friday.chat"], "env": env}}}
        from .server import INSTRUCTIONS
        args = [find_claude(), "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
                "--system-prompt", INSTRUCTIONS + TYPED + highres.GUIDANCE + (spoken() if self.voice else ""),
                "--mcp-config", json.dumps(config), "--strict-mcp-config",
                "--tools", "", "--allowedTools", f"mcp__{SERVER}", "--permission-mode", "dontAsk",
                "--setting-sources", "", "--disable-slash-commands"]
        model = os.environ.get("LOUPE_CHAT_MODEL")
        if model:
            args += ["--model", model]
        if session:
            args += ["--resume", session]
        return args

    def _environment(self):
        # His subscription login, never a metered API key that happens to be in the shell.
        env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
        env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"
        return env

    def send(self, message, project=None):
        """Yield events for one message: hazard, delta, work, pending, done, error."""
        message = str(message).strip()
        if not message or len(message) > 4000:
            raise ValueError("type a message (up to 4000 characters)")
        if project:
            project = existing_project(self.root, project).name
        if not find_claude():
            raise ValueError("I can't find Claude Code on this computer. Install it and run `claude` once to sign in.")
        if not self.busy.acquire(blocking=False):
            raise ValueError("Friday is still answering the last one")
        return self._turn(message, project)

    def _turn(self, message, project):
        try:
            session_file = chat_dir(self.root) / "session.json"
            last = history(self.root)
            notes = []
            for entry in reversed(last):
                if entry["role"] != "note":
                    break
                notes.insert(0, entry["text"])
            say(self.root, "you", message, project=project)
            prompt = f"[Project open in the dashboard: {project or 'none'}]\n"
            if notes:
                prompt += f"[Since your last reply, from the buttons: {' '.join(notes)}]\n"
            prompt += message
            warn = hazard(message)
            if warn:
                yield {"type": "hazard", "text": warn.rstrip("; ") + "."}
            session = _read(session_file, {}).get("id")
            before = {a["id"] for a in pending(self.root)}
            state = {"text": "", "work": [], "session": None, "error": "", "got": False}
            for attempt in (session, None) if session else (None,):
                try:
                    yield from self._run(self.command(project, uuid.uuid4().hex, attempt), prompt, state)
                except OSError as e:
                    state["error"] = f"I couldn't start Claude Code ({type(e).__name__})."
                if state["got"] or not attempt or "No conversation found" not in state["error"]:
                    break
                state["error"] = ""
            if state["session"]:
                _write(session_file, {"id": state["session"]})
            for action in pending(self.root):
                if action["id"] not in before:
                    yield {"type": "pending", "action": action}
            text = state["text"].strip()
            if state["error"]:
                say(self.root, "error", state["error"], work=state["work"])
                if text:
                    say(self.root, "friday", text)
                yield {"type": "error", "text": state["error"]}
            else:
                say(self.root, "friday", text, work=state["work"], hazard=warn.rstrip("; "))
                yield {"type": "done", "text": text}
        finally:
            self.process = None
            self.busy.release()

    def _run(self, command, prompt, state):
        errors = chat_dir(self.root) / "claude-errors.log"
        with open(errors, "w", encoding="utf-8") as err:
            self.process = process = subprocess.Popen(
                command, cwd=chat_dir(self.root), env=self._environment(), stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8", errors="replace")
            timer = threading.Timer(TURN_SECONDS, process.terminate)
            timer.start()
            finished = False
            try:
                with contextlib.suppress(BrokenPipeError):
                    process.stdin.write(prompt)
                    process.stdin.close()
                for line in process.stdout:
                    try:
                        item = json.loads(line)
                    except ValueError:
                        continue
                    yield from self._read_item(item, state)
                    finished = finished or item.get("type") == "result"
                process.wait()
            finally:
                timer.cancel()
                if process.poll() is None:
                    process.terminate()
                    process.wait()
                process.stdout.close()
        if not finished and not state["error"]:
            said = errors.read_text(encoding="utf-8", errors="replace").strip()
            state["error"] = (said.splitlines()[-1][:400] if said else
                              "Claude stopped before finishing. Check the live feed for what got done.")

    def _read_item(self, item, state):
        kind = item.get("type")
        if item.get("session_id"):
            state["session"] = item["session_id"]
        if kind == "stream_event":
            event = item.get("event") or {}
            delta = event.get("delta") or {}
            piece = delta.get("text", "") if delta.get("type") == "text_delta" else ""
            if event.get("type") == "content_block_start" and (event.get("content_block") or {}).get("type") == "text":
                piece = "\n" if state["text"] else ""
            if piece:
                state["got"] = True
                state["text"] += piece
                yield {"type": "delta", "text": piece}
        elif kind == "user":  # tool results: show the formula exactly as the calc tool wrote it
            content = (item.get("message") or {}).get("content")
            for block in content if isinstance(content, list) else []:
                if not isinstance(block, dict) or block.get("type") != "tool_result":
                    continue
                state["got"] = True
                body = block.get("content")
                if isinstance(body, list):
                    body = "".join(b.get("text", "") for b in body if isinstance(b, dict))
                try:
                    out = json.loads(body)
                    out = out.get("result", out)
                    work = out.get("show_your_work")
                except (ValueError, TypeError, AttributeError):
                    continue
                if work:
                    state["work"].append(work)
                    yield {"type": "work", "text": work}
        elif kind == "result" and item.get("is_error"):
            state["error"] = str(item.get("result") or item.get("subtype") or "Claude reported an error")[:400]
            errors = item.get("errors")
            if errors:
                state["error"] = "; ".join(map(str, errors))[:400]


# The MCP server the headless session talks to

class ChatBench(Bench):
    """Friday's bench with its own open project and waiting reading, so typing never disturbs the glasses."""

    def _state_path(self):
        return chat_dir(self.root) / "state.json"

    def _state(self):
        return _read(self._state_path(), {})

    def _save_state(self, **changes_):
        _write(self._state_path(), {**self._state(), **changes_})


def _files(base):
    return {p.relative_to(base).as_posix() for folder in MADE_IN for p in (base / folder).glob("*") if p.is_file()}


def _designs(base):
    return {d.name: sorted((p.relative_to(d).as_posix(), p.stat().st_mtime_ns, p.stat().st_size)
                           for p in d.rglob("*") if p.is_file())
            for d in (base / "hardware").glob("*") if d.is_dir()}


def tracked(bench, name, fn):
    """Wrap a tool so whatever it changes shows up in the feed with Undo."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        base = bench.project.dir
        before = None
        if name in FILE_TOOLS:
            before = _files(base)
        elif name == "save_board":
            board = str(kwargs.get("board", args[0] if args else ""))
            row = next(iter(bench._rows("Boards", board)), None)
            before = {k: row.get(k) for k in store.SHEETS["Boards"]} if row else None
        elif name == "view":
            before = set(bench.project.load().sheetnames)
        elif name == "save_board_map":
            path = base / "map.json"
            before = path.read_text(encoding="utf-8") if path.is_file() else None
        elif name == "design_pcb":
            backup = _trash_folder(bench.root, "design-backup")
            if (base / "hardware").is_dir():
                shutil.copytree(base / "hardware", backup, dirs_exist_ok=True)
            before = (_designs(base), backup.name)
        out = fn(*args, **kwargs)
        if isinstance(out, dict) and out.get("error") and name != "design_pcb":
            return out
        if name in FILE_TOOLS:
            new = sorted(_files(base) - before)
            if new:
                record(base, f"Made {', '.join(new)}", {"type": "new_files", "files": new})
        elif name == "save_board":
            board = str(kwargs.get("board", args[0] if args else ""))
            record(base, f"Saved board {board}", {"type": "board", "board": board, "before": before,
                                                  "target": f"board {board}"})
        elif name == "view":
            for title in sorted(set(bench.project.load().sheetnames) - before - set(store.SHEETS)):
                record(base, f"Added sheet {title} to the workbook", {"type": "view", "title": title})
        elif name == "save_board_map":
            record(base, "Updated the board map", {"type": "map", "before": before, "target": "map"})
        elif name == "design_pcb":
            old, backup = before
            now = _designs(base)
            changed = sorted(n for n in now if now[n] != old.get(n))
            if changed:
                record(base, f"PCB design {', '.join(changed)}",
                       {"type": "design", "changed": changed, "before": backup, "target": "design"})
        return out
    return wrapper


def guarded(bench, name, fn, turn):
    """Typed readings are marked as typed, and can't be confirmed by the same message that staged them."""
    marker = chat_dir(bench.root) / "staged_turn.json"
    if name == "stage_reading":
        @functools.wraps(fn)
        def stage(*args, **kwargs):
            if kwargs.get("source", "voice") == "voice":
                kwargs["source"] = "typed"
            _write(marker, {"turn": turn})
            return fn(*args, **kwargs)
        return stage
    if name == "confirm_reading":
        @functools.wraps(fn)
        def confirm_(*args, **kwargs):
            if _read(marker, {}).get("turn") == turn:
                return {"say": "Not saved yet. I need your yes first.", "waiting_for_yes": True}
            return fn(*args, **kwargs)
        return confirm_
    return fn


def spoken():
    """What changes when he is talking rather than typing."""
    from .voice import INSTRUCTIONS  # voice imports this module
    return ("\nThis session is different from the above: he is talking, and your reply is read aloud. There is no "
            "Confirm button, and propose_delete_project and propose_remove are not offered. His message is the "
            "words he said.\n" + INSTRUCTIONS)


def build(root=None, project=None, turn="", voice=False):
    """The tool server for one message."""
    try:  # mcp 2.x renamed FastMCP
        from mcp.server.mcpserver import MCPServer as FastMCP
    except ImportError:
        from mcp.server.fastmcp import FastMCP
    from . import server
    from .dashboard import data
    from .hw import tools as hw

    root = _root(root).resolve()
    state_path = chat_dir(root) / "state.json"
    if project:
        _write(state_path, {**_read(state_path, {}), "project": existing_project(root, project).name})
    bench = ChatBench(root)
    hw.Bench = lambda: bench  # this process only: the hardware tools follow the chat's project
    hw.current_project = lambda: bench.project.dir
    mcp = FastMCP(SERVER, instructions=server.INSTRUCTIONS + TYPED + highres.GUIDANCE + (spoken() if voice else ""))

    def register(name, fn):
        @functools.wraps(fn)
        def run(*args, **kwargs):
            with contextlib.suppress(OSError, ValueError):
                events.set_status(root, friday="thinking")
            try:
                out = fn(*args, **kwargs)
            except (ValueError, KeyError, TypeError, OSError) as e:
                out = {"say": f"Sorry, that didn't work: {e}", "error": True}
            finally:
                with contextlib.suppress(OSError, ValueError):
                    events.set_status(root, friday="idle")
            hook = getattr(server, "feed", None)  # flagged and heard lines, if the voice server has the hook
            if hook and isinstance(out, dict):
                saved, server.bench = server.bench, bench
                try:
                    hook(name, args, kwargs, out)
                finally:
                    server.bench = saved
            return out
        mcp.tool()(run)

    for name in BENCH_TOOLS:
        register(name, guarded(bench, name, tracked(bench, name, getattr(bench, name)), turn))

    class Hardware:  # hw.register() asks for .tool(); hand its functions to the same wrappers
        def tool(self):
            return lambda fn: register(fn.__name__, tracked(bench, fn.__name__, fn))

    hw.register(Hardware())
    register("highres_photo", highres.photo_tool(lambda: bench.project.dir, root))

    def open_project(name: str, create: bool = False) -> dict:
        """Switch to a project by name. create=true only when he asks for a new project."""
        try:
            base = existing_project(root, name)
        except ValueError:
            if not create:
                raise
            if not data.NAME.fullmatch(name):
                raise ValueError("use letters, numbers, spaces, - and _ in a project name") from None
            out = bench.open_project(name)
            bench.project.flush()
            (bench.project.dir / "photos").mkdir(exist_ok=True)  # what makes an empty project show up
            record(root, f"New project {name}", {"type": "new_project", "name": name})
            return out
        return bench.open_project(base.name)

    def list_projects() -> dict:
        """The projects that exist, and which one is open."""
        return {"projects": [p["name"] for p in data.projects(root)], "open": bench.project.name}

    def list_formulas() -> dict:
        """Named formulas for calculate(), with their inputs. Raw expressions also work."""
        return {name: {"expression": f[0], "inputs": f[1]} for name, f in calc.FORMULAS.items()}

    def list_files() -> dict:
        """Files in the open project (photos, drafts, exports and so on), for propose_remove."""
        base = bench.project.dir
        return {"files": [p.relative_to(base).as_posix() for folder in REMOVABLE
                          for p in sorted((base / folder).rglob("*")) if p.is_file() and not p.is_symlink()][:200]}

    def propose_delete_project(name: str) -> dict:
        """Ask to delete a project. Only puts a Confirm button in the chat; nothing is deleted by this call."""
        action = propose_project(root, name)
        return {"say": f"Press Confirm and {action['project']} moves to the trash; you can Undo it.",
                "waiting_for_button": True, "holds": action["details"]}

    def propose_remove_data(ids: list[str] | None = None, files: list[str] | None = None) -> dict:
        """Ask to remove logged entries (IDs like V3, I3, R3, V_out, CALC1, P2, N1) or files from the open project.
        Only puts a Confirm button in the chat; nothing is removed by this call."""
        action = propose_remove(root, bench.project.name, ids, files)
        return {"say": "Press Confirm to move that to the trash; you can Undo it.",
                "waiting_for_button": True, "holds": action["details"]}

    propose_remove_data.__name__ = "propose_remove"
    buttons = () if voice else (propose_delete_project, propose_remove_data)
    for fn in (open_project, list_projects, list_formulas, list_files, *buttons):
        register(fn.__name__, fn)
    if voice:
        from . import voice as voice_tools
        voice_tools.register(mcp, bench, turn)
    return mcp


def main():
    build(project=os.environ.get("LOUPE_CHAT_PROJECT") or None, turn=os.environ.get("LOUPE_CHAT_TURN", ""),
          voice=os.environ.get("LOUPE_VOICE") == "1").run()


if __name__ == "__main__":
    main()
