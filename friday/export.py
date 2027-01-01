"""Export chosen project data to a shareable .xlsx (or .zip), and send it only after an explicit yes.

Only real logged data goes in. Workbook formulas are kept. Home-folder paths are scrubbed from cells and
text files, and photo metadata (which can hold GPS) is dropped.
"""
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile
from pathlib import Path

from . import events, store

SHEET_CHOICES = {"readings": "Readings", "calculations": "Calculations", "parts": "Parts", "notes": "Notes"}
FILE_CHOICES = ("schematics", "photos", "pcb")
DEFAULT = ("readings", "calculations")
IMAGES = (".jpg", ".jpeg", ".png", ".webp")
TEXT_FILES = (".json", ".csv", ".md", ".txt", ".net", ".svg", ".kicad_sch", ".kicad_pcb", ".kicad_pro", ".dsn", ".ses")
# A user's home folder, whatever machine it came from.
HOME = re.compile(r"(/Users/|/home/|[A-Za-z]:\\Users\\)[^/\\\s\"']+")


def scrub(text):
    return HOME.sub("~", text.replace(str(Path.home()), "~"))


def project_files(project_dir, choice):
    """Real files of one kind, never following a link out of the project."""
    base = Path(project_dir).resolve()
    out = []
    for path in sorted(base.rglob("*")):
        rel = path.relative_to(base)
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(base):
            continue
        if any(p.startswith(".") for p in rel.parts) or rel.parts[0] in ("backups", "exports", "drafts"):
            continue
        suffix = path.suffix.lower()
        is_schematic = rel.parts[0] == "schematics" or suffix == ".kicad_sch" or path.name == "schematic.pdf"
        kind = ("schematics" if is_schematic else "photos" if rel.parts[0] == "photos"
                else "pcb" if rel.parts[0] in ("pcb", "hardware") else None)
        if kind == choice:
            out.append((path, rel.as_posix()))
    return out


def _workbook(project, sheets, path):
    wb = project.load()
    for ws in list(wb.worksheets):
        if ws.title not in sheets:
            wb.remove(ws)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.data_type != "f":
                    clean = scrub(cell.value)
                    if clean != cell.value:
                        store.put(cell, clean)
    wb.properties.creator = wb.properties.lastModifiedBy = "Loupe"
    wb.save(path)


def _payload(path):
    suffix = path.suffix.lower()
    if suffix in TEXT_FILES:
        return scrub(path.read_text(encoding="utf-8", errors="replace")).encode("utf-8")
    if suffix in IMAGES:
        from PIL import Image, ImageOps
        with Image.open(path) as im:
            clean = ImageOps.exif_transpose(im)
            clean.info.clear()
            out = io.BytesIO()
            clean.save(out, "JPEG" if suffix in (".jpg", ".jpeg") else suffix[1:].upper(), quality=92)
        return out.getvalue()
    return path.read_bytes()


def export(project, include=DEFAULT):
    """Write into <project>/exports/ and return {"file", "included", "say"}."""
    include = [str(c).lower() for c in include]
    bad = [c for c in include if c not in SHEET_CHOICES and c not in FILE_CHOICES]
    if bad or not include:
        raise ValueError("choose from readings, calculations, parts, notes, schematics, photos, pcb")
    book = project.load()

    def has_rows(sheet):
        return sheet in book.sheetnames and any(True for _ in store.rows(book[sheet]))

    sheets = [s for c, s in SHEET_CHOICES.items() if c in include and has_rows(s)]
    # Calculation formulas look up readings by ID; without that sheet they would break.
    added = "Calculations" in sheets and "Readings" not in sheets and has_rows("Readings")
    if added:
        sheets.insert(0, "Readings")
    files = [f for c in FILE_CHOICES if c in include for f in project_files(project.dir, c)]
    if not sheets and not files:
        raise ValueError("there's nothing logged to export yet")
    folder = project.dir / "exports"
    folder.mkdir(exist_ok=True)
    stem = f"{project.name} {store.now().replace(':', '').replace(' ', '_')}-{uuid.uuid4().hex[:4]}"
    with tempfile.TemporaryDirectory() as tmp:
        xlsx = Path(tmp) / f"{project.name}.xlsx"
        if sheets:
            _workbook(project, sheets, xlsx)
        if files:
            out = folder / f"{stem}.zip"
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
                if sheets:
                    z.write(xlsx, xlsx.name)
                for path, name in files:
                    z.writestr(name, _payload(path))
        else:
            out = folder / f"{stem}.xlsx"
            shutil.move(xlsx, out)
    note = " Readings came too, because the calculations use them." if added else ""
    events.log(project.dir, "export", f"Exported {out.name}")
    return {"file": str(out), "included": sheets + [c for c in FILE_CHOICES if c in include and files],
            "say": f"Exported {out.name}.{note}"}


# Sending: nothing leaves until the user has heard who it goes to and said yes

ADDRESS = re.compile(r"[^@\s<>,;\"']+@[^@\s<>,;\"']+\.[A-Za-z]{2,}")
YES = re.compile(r"\s*(yes|yeah|yep)?[\s,]*(send it|send that|yes)[.! ]*", re.I)


def find_recipient(root, who):
    """From <root>/contacts.json ({"Ryan Lee": "ryan@example.com"}) or an address the user gave. Never guessed."""
    who = str(who).strip()
    if ADDRESS.fullmatch(who):
        return who, who
    try:
        contacts = json.loads((Path(root) / "contacts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        contacts = {}
    words = who.lower().split()
    hits = [(n, a) for n, a in contacts.items() if words and all(w in n.lower().split() for w in words)]
    if len(hits) != 1:
        raise ValueError(f"I have {len(hits)} saved contacts matching {who}; which address should I use?")
    if not ADDRESS.fullmatch(str(hits[0][1])):
        raise ValueError(f"the saved address for {hits[0][0]} doesn't look right")
    return hits[0]


def prepare_send(project, who, include=DEFAULT):
    """Export and hold a draft. Returns what to read back; sends nothing."""
    name, address = find_recipient(project.dir.parent, who)
    made = export(project, include)
    draft = {"id": uuid.uuid4().hex[:8], "name": name, "to": address, "file": made["file"],
             "subject": f"{project.name}: data from Loupe",
             "body": f"Attached: {', '.join(made['included'])} for {project.name}."}
    (project.dir / "exports" / "pending_send.json").write_text(json.dumps(draft), encoding="utf-8")
    return {"id": draft["id"], "say": f"Send {Path(made['file']).name} to {name} at {address}? "
                                      f"It has {', '.join(made['included'])}."}


def mac_mail(draft):
    """Send through Mac Mail. Values are passed as arguments, never pasted into the script."""
    if sys.platform != "darwin":
        raise ValueError("sending needs Mac Mail; the file is in the exports folder")
    script = """on run argv
tell application "Mail"
  set m to make new outgoing message with properties {subject:item 2 of argv, content:item 3 of argv}
  tell m
    make new to recipient with properties {address:item 1 of argv}
    make new attachment with properties {file name:(POSIX file (item 4 of argv))} at after last paragraph
  end tell
  delay 2
  send m
end tell
end run"""
    subprocess.run(["osascript", "-e", script, draft["to"], draft["subject"], draft["body"], draft["file"]],
                   check=True, timeout=60)


def confirm_send(project, draft_id, user_said, sender=mac_mail):
    """`user_said` is the user's own reply. `sender` is where an existing email feature plugs in."""
    path = project.dir / "exports" / "pending_send.json"
    try:
        draft = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("there's no email waiting") from None
    if draft["id"] != draft_id:
        raise ValueError("that isn't the email I read back")
    if not YES.fullmatch(str(user_said)):
        return {"sent": False, "say": "Okay, not sending."}
    path.unlink()  # one yes, one send, even if the send fails
    sender(draft)
    events.log(project.dir, "sent", f"Emailed {Path(draft['file']).name} to {draft['name']} <{draft['to']}>")
    return {"sent": True, "say": f"Sent to {draft['name']}."}
