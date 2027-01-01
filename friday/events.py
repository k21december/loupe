"""The live feed and status the dashboard shows. Plain files inside ~/Friday, nothing else.

feed.jsonl (per project) holds what Friday heard, flagged or sent. Logged items are read straight from the
store's journal, so they appear without any hook. status.json (in the root) holds glasses and voice state.
"""
import datetime as dt
import json
from pathlib import Path

from . import store

KINDS = ("heard", "flagged", "fix", "note", "sent", "export")
STATES = ("idle", "listening", "thinking", "speaking")
STALE_SECONDS = 90
UNDOABLE = ("Readings", "Calculations", "Parts", "Notes")


def lines(path):
    """JSON lines, skipping a torn or edited one."""
    out = []
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for line in text.split("\n"):
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            out.append(item)
    return out


def log(project_dir, kind, text):
    """Add one feed entry. Friday's server calls this for heard and flagged things."""
    if kind not in KINDS:
        raise ValueError(f"unknown feed kind {kind}")
    Path(project_dir).mkdir(parents=True, exist_ok=True)
    with open(Path(project_dir) / "feed.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"time": store.now(), "kind": kind, "text": str(text)[:2000]}, ensure_ascii=False) + "\n")


def set_status(root, glasses=None, friday=None):
    """glasses: True or False. friday: one of STATES."""
    if friday is not None and friday not in STATES:
        raise ValueError(f"unknown state {friday}")
    Path(root).mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now().isoformat()
    new = status(root)
    if glasses is not None:
        new.update(glasses=bool(glasses), glasses_at=now)
    if friday is not None:
        new.update(friday=friday, friday_at=now)
    (Path(root) / "status.json").write_text(json.dumps(new), encoding="utf-8")


def status(root):
    """Only what was reported recently. Anything old or missing is None: unknown, never assumed."""
    try:
        data = json.loads((Path(root) / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    out = {}
    for key in ("glasses", "friday"):
        try:
            age = (dt.datetime.now() - dt.datetime.fromisoformat(data[f"{key}_at"])).total_seconds()
        except (KeyError, TypeError, ValueError):
            age = None
        fresh = age is not None and age < STALE_SECONDS
        out[key] = data.get(key) if fresh else None
        if fresh:
            out[f"{key}_at"] = data[f"{key}_at"]
    return out


def _describe(sheet, row):
    if sheet == "Readings":
        conf = row.get("Confidence")
        extra = f" · confidence {conf}" if conf not in (None, "") else ""
        return f"{row.get('Value')} {row.get('Unit')} · {row.get('Name')}{extra}"
    if sheet == "Calculations":
        return f"Calculated {row.get('Label') or row.get('Expression')}"
    if sheet == "Parts":
        return f"Part: {row.get('Part')} {row.get('Value') or ''}".strip()
    return f"Note: {row.get('Note')}"


def feed(project_dir, limit=100):
    """Newest first. Logged entries carry an `undo` id while they can still be removed."""
    project_dir = Path(project_dir)
    journal = lines(project_dir / "journal.jsonl")
    undone = {(o.get("sheet"), i) for o in journal if o.get("type") == "undo"
              for i in o.get("ids", [o.get("id")])}
    out = [e for e in lines(project_dir / "feed.jsonl") if e.get("kind") in KINDS]
    for op in journal:
        sheet = op.get("sheet")
        if op.get("type") not in ("add", "batch") or sheet not in UNDOABLE:
            continue
        for row in op.get("rows") or [op.get("row") or {}]:
            removed = (sheet, row.get("ID")) in undone
            reading = {key.lower(): row.get(key) for key in ("Value", "Unit", "Name", "Confidence")} \
                if sheet == "Readings" else None
            out.append({"time": row.get("Time", ""), "kind": "logged", "id": row.get("ID"),
                        "text": _describe(sheet, row), "reading": reading, "removed": removed,
                        "undo": None if removed else {"sheet": sheet, "id": row.get("ID")}})
    out.sort(key=lambda e: str(e.get("time", "")))
    return out[::-1][:limit]


def undo(project, sheet, item_id):
    """Remove one logged row through the store, so the workbook and journal stay in step."""
    if sheet not in UNDOABLE:
        raise ValueError("that can't be undone")
    live = any(e.get("undo") == {"sheet": sheet, "id": item_id} for e in feed(project.dir, limit=10**9))
    if not live:
        raise ValueError("that entry is already gone")
    project.submit({"type": "undo", "sheet": sheet, "ids": [item_id]})
