"""Turn a project folder into the JSON the page draws. Reads only; nothing is invented."""
import csv
import json
import re
import sys
from pathlib import Path

from .. import calc, chat, circuit, events, export, store
from ..bench import Bench

NAME = re.compile(r"[A-Za-z0-9_-]([A-Za-z0-9 _-]{0,60}[A-Za-z0-9_-])?")
MARKERS = ("journal.jsonl", "feed.jsonl", "chat_changes.jsonl", "map.json", "photos", "hardware", "schematics", "pcb")


def project_dir(root, name):
    """An existing project folder directly under root, or ValueError."""
    path = Path(root) / name
    if not NAME.fullmatch(name) or path.is_symlink() or not path.is_dir():
        raise ValueError("no such project")
    return path


def is_project(path):
    return (path.is_dir() and not path.is_symlink() and bool(NAME.fullmatch(path.name))
            and any((path / m).exists() for m in (*MARKERS, f"{path.name}.xlsx")))


def projects(root):
    out = []
    for path in Path(root).iterdir() if Path(root).is_dir() else []:
        if not is_project(path):
            continue
        times = [p.stat().st_mtime for p in (path / n for n in (*MARKERS, f"{path.name}.xlsx")) if p.exists()]
        out.append({"name": path.name, "active": max(times, default=0),
                    "sample": (path / ".loupe-sample").exists()})
    return sorted(out, key=lambda p: -p["active"])


def signature(root, name):
    """Changes whenever anything the page shows changes."""
    paths = [Path(root), Path(root) / "status.json", Path(root) / chat.CHANGES]
    if name:
        base = Path(root) / name
        paths += [base, base / "map.json", base / "feed.jsonl", base / "journal.jsonl", base / chat.CHANGES,
                  base / f"{name}.xlsx",
                  base / "photos", base / "schematics", base / "pcb", base / "hardware",
                  *base.glob("hardware/*/report.json")]
    marks = [(str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths if p.exists()]
    state = events.status(root)
    return json.dumps([marks, state.get("glasses"), state.get("friday")])


def _json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def designs(base):
    out = []
    for report in sorted(base.glob("hardware/*/report.json"), reverse=True):
        data = _json(report)
        if not isinstance(data, dict):
            continue
        folder = report.parent
        rel = lambda p: p.relative_to(base).as_posix()
        out.append({"name": folder.name, "status": export.scrub(str(data.get("status", ""))),
                    "passed": data.get("passed") is True, "checks": data.get("checks") or [],
                    "review": data.get("review") or [], "hazard": data.get("hazard", ""),
                    "description": data.get("description", ""),
                    "renders": [rel(p) for p in sorted(folder.glob("renders/*.png"))],
                    "files": [rel(folder / n) for n in ("schematic.pdf", "bom.csv", "gerbers-DRAFT.zip")
                              if (folder / n).is_file()]})
    return out


def _component(ref, kind="", value="", confidence=None, pins=(), photo=None, box=None):
    return {"ref": str(ref), "type": str(kind), "value": str(value), "confidence": confidence,
            "pins": [{"pin": str(p), "net": str(n)} for p, n in pins], "photo": photo, "box": box}


def _design_map(spec_file, spec):
    parts = [_component(p.get("ref"), str(p.get("symbol", "")).split(":")[-1], p.get("value", ""),
                        pins=(p.get("pins") or {}).items()) for p in spec["parts"]]
    return {"source": f"KiCad design {spec_file.parent.name}", "components": parts, "highlight": None}


def board_map(base, boards):
    """A schematic drawn from his description, if newer than the photo mapping; else that mapping (map.json),
    else a saved netlist, else the newest KiCad design."""
    saved = base / "map.json"
    since = saved.stat().st_mtime_ns if saved.is_file() else 0
    newest = max(base.glob("hardware/*/spec.json"), key=lambda p: p.stat().st_mtime_ns, default=None)
    if newest and newest.stat().st_mtime_ns > since:
        spec = _json(newest)
        if isinstance(spec, dict) and spec.get("drawn") and spec.get("parts"):
            return _design_map(newest, spec)
    mapped = _json(base / "map.json")
    if isinstance(mapped, dict) and mapped.get("components"):
        parts = []
        for c in mapped["components"]:
            if not isinstance(c, dict) or not c.get("ref"):
                continue
            box, conf = c.get("box"), c.get("confidence")
            good = isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) for v in box)
            pins = c.get("pins") if isinstance(c.get("pins"), dict) else {}
            parts.append(_component(c["ref"], c.get("type", ""), c.get("value", ""),
                                    conf if isinstance(conf, (int, float)) else None, pins.items(),
                                    c.get("photo"), box if good else None))
        return {"source": "Friday's board mapping", "components": parts, "highlight": mapped.get("highlight")}
    for row in reversed(boards):
        try:
            net = circuit.normalise(json.loads(row["Netlist"]))
        except (ValueError, KeyError, TypeError):
            continue
        units = {"R": "Ω", "V": "V", "D": "V"}
        parts = [_component(p["name"], p["type"], calc.pretty(p["value"], units[p["type"]]),
                            pins=(("a", p["a"]), ("b", p["b"]))) for p in net]
        return {"source": f"saved netlist, board {row.get('Board')}", "components": parts, "highlight": None}
    for spec_file in sorted(base.glob("hardware/*/spec.json"), reverse=True):
        spec = _json(spec_file)
        if isinstance(spec, dict) and spec.get("parts"):
            return _design_map(spec_file, spec)
    return {"source": None, "components": [], "highlight": None}


def project(root, name):
    base = project_dir(root, name)
    bench = Bench(root)
    bench.project = store.Project(root, name)
    problem, rows = "", {}
    try:
        book = bench.project.load()
        for sheet in store.SHEETS:
            rows[sheet] = [row for _, row in store.rows(book[sheet])] if sheet in book.sheetnames else []
    except Exception as e:  # an unreadable workbook must not blank the whole page
        problem = f"I can't read the workbook ({type(e).__name__})."
        rows = {sheet: [] for sheet in store.SHEETS}
    readings = []
    for r in rows["Readings"]:
        value = r.get("Value")
        try:
            si, unit = calc.parse_quantity(f"{float(value)!r} {r.get('Unit') or ''}")
        except (ValueError, TypeError):
            si, unit = None, ""
        readings.append({"component": r.get("Component"), "id": r.get("ID"), "board": r.get("Board"), "name": r.get("Name"), "value": value,
                         "unit": r.get("Unit"), "si": si, "si_unit": unit, "time": r.get("Time"),
                         "confidence": r.get("Confidence"), "source": r.get("Source"), "photo": r.get("Photo")})
    calcs = []
    for c in rows["Calculations"]:
        value, unit = bench._result(c["ID"])
        inputs = []
        try:
            for key, item in json.loads(c["Inputs"]).items():
                ref = item.get("ref")
                if ref:
                    v, u = bench._result(ref)
                    shown = calc.pretty(v, u) if v is not None else u
                else:
                    shown = calc.pretty(item["si"], item["unit"])
                inputs.append({"name": key, "ref": ref, "value": shown})
        except (ValueError, KeyError, TypeError, AttributeError):
            inputs = []
        calcs.append({"id": c["ID"], "label": c.get("Label"), "expression": c.get("Expression"), "inputs": inputs,
                      "result": calc.pretty(value, unit) if value is not None else unit, "time": c.get("Time")})
    bom = []
    for path in sorted(base.glob("hardware/*/bom.csv")):
        try:
            with open(path, newline="", encoding="utf-8") as f:
                bom.append({"design": path.parent.name, "rows": list(csv.DictReader(f))})
        except (OSError, ValueError, csv.Error):
            pass
    files = [{"path": rel, "kind": kind} for kind in export.FILE_CHOICES
             for _, rel in export.project_files(base, kind)]
    files += [{"path": p.relative_to(base).as_posix(), "kind": "documents"}
              for p in sorted(base.glob("datasheets/*")) if p.is_file() and not p.is_symlink()]
    photos = [f["path"] for f in files if f["kind"] == "photos" and f["path"].lower().endswith(export.IMAGES)]
    return {"name": name, "sample": (base / ".loupe-sample").exists(), "problem": problem,
            "readings": readings, "calculations": calcs,
            "parts": [{k: r.get(k) for k in ("ID", "Board", "Part", "Value", "Qty", "Notes")} for r in rows["Parts"]],
            "notes": [{k: r.get(k) for k in ("ID", "Board", "Note", "Time")} for r in rows["Notes"]],
            "boards": [{k: r.get(k) for k in ("Board", "Description", "Left off")} for r in rows["Boards"]],
            "bom": bom, "files": files, "photos": photos, "designs": designs(base),
            "map": board_map(base, rows["Boards"]), "feed": chat.feed(root, base),
            "workbook": f"{name}.xlsx" if (base / f"{name}.xlsx").is_file() else None,
            "can_open": sys.platform in ("darwin", "linux")}
