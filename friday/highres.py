"""High-res photo mode: full 12 MP photos from the glasses' capture button, by way of iCloud Photos.

Capture button -> Meta AI app saves to iPhone Photos -> iCloud Photos -> this Mac. Loupe only reads a folder on
this Mac (LOUPE.md, "High-res photos"), and copies what is new and from the glasses into the open project.
Originals are never changed. Off unless he turns it on in the dashboard's Settings.

The watched folder can be his whole photo library, so a photo is taken only if its camera tag says Meta, Ray-Ban
or Oakley and it was taken after the mode was turned on. `any_camera` drops both rules, for a folder that only
ever holds glasses photos. Copies are re-saved upright without EXIF, so no location travels with a project.

  python -m friday.highres --check PHOTO    what camera a photo says it came from, and whether it would be taken
"""
import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import events, store

DEFAULT_FOLDER = "~/Pictures/Loupe Glasses"
PREFIX = "hires-"
CAMERAS = re.compile(r"\bmeta\b|ray-?ban|oakley", re.I)
SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".heic"}
MAX_BYTES = 40 * 1024 * 1024
FULL_MP = 5  # below this it is not the full photo (a preview, or a shrunk copy)
CLOCK_SLACK = 600  # seconds the glasses' and the Mac's clocks may disagree
VIEW_EDGE = 1568  # longest side of the picture handed to Claude; a zoomed box keeps the photo's own pixels
EVERY = 5  # seconds between looks


def _read(path, default):
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    return value if isinstance(value, type(default)) else default


def _write(path, value):
    tmp = Path(f"{path}.{os.getpid()}-{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


@contextlib.contextmanager
def _locked(root):
    """The dashboard and both tool servers may look at the same moment."""
    Path(root).mkdir(parents=True, exist_ok=True)
    with open(Path(root) / ".highres.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def settings(root):
    saved = _read(Path(root) / "settings.json", {})
    return {"highres": saved.get("highres") is True, "folder": str(saved.get("folder") or DEFAULT_FOLDER),
            "any_camera": saved.get("any_camera") is True}


def on(root):
    return settings(root)["highres"]


def watched(folder):
    """The folder to read. A Photos library stands for its originals."""
    path = Path(folder).expanduser()
    return path / "originals" if path.suffix.lower() == ".photoslibrary" else path


def scan(folder):
    """{path under the folder: [size, modified]} for the photos in it and below. Links are not followed."""
    os.listdir(folder)  # os.walk would hide "macOS won't let you read this"
    out = {}
    for here, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            path = Path(here) / name
            if name.startswith(".") or path.suffix.lower() not in SUFFIXES or path.is_symlink():
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            if 0 < stat.st_size <= MAX_BYTES:
                out[path.relative_to(folder).as_posix()] = [stat.st_size, stat.st_mtime_ns]
    return out


def _check_folder(root, folder):
    path = watched(folder)
    if not path.is_absolute():
        raise ValueError("give the whole folder path, starting with / or ~")
    real, home, mine = path.resolve(), Path.home().resolve(), Path(root).resolve()
    if home.is_relative_to(real) or mine.is_relative_to(real):
        raise ValueError("pick a narrower folder than that")
    if real.is_relative_to(mine) and "photos" in real.relative_to(mine).parts:
        raise ValueError("that is a project's own photos folder")
    if str(folder) == DEFAULT_FOLDER:
        path.mkdir(parents=True, exist_ok=True)
    if not path.is_dir():
        raise ValueError(f"there is no folder at {path}")
    try:
        return path, scan(path)
    except PermissionError:
        raise ValueError(f"macOS won't let Loupe read {path}; see LOUPE.md, 'High-res photos'") from None


def save_settings(root, highres=None, folder=None, any_camera=None):
    """Change the settings. Turning the mode on, or changing what it watches, starts from now: photos already
    in the folder are left alone."""
    with _locked(root):
        old = settings(root)
        new = {"highres": old["highres"] if highres is None else highres is True,
               "folder": old["folder"] if folder is None else str(folder).strip() or DEFAULT_FOLDER,
               "any_camera": old["any_camera"] if any_camera is None else any_camera is True}
        if new["highres"] and new != old:
            _, there = _check_folder(root, new["folder"])
            state = _read(Path(root) / "highres.json", {})
            _write(Path(root) / "highres.json", {"since": time.time(), "seen": there,
                                                 "hashes": state.get("hashes", [])})
        _write(Path(root) / "settings.json", new)
    return new


def status(root):
    state = _read(Path(root) / "highres.json", {})
    return {**settings(root), "problem": state.get("problem", ""), "skipped": state.get("skipped", ""),
            "last": state.get("last", "")}


def active_project(root):
    """The project Friday last worked in: the glasses' or the dashboard chat's, whichever changed last."""
    found = []
    for path in (Path(root) / "state.json", Path(root) / ".chat" / "state.json"):
        name = _read(path, {}).get("project")
        if isinstance(name, str) and name and (Path(root) / name).is_dir():
            found.append((path.stat().st_mtime_ns, name))
    return store.Project(root, max(found)[1] if found else "bench")


def _open(path):
    """(image, camera tag, when taken or None). Raises OSError on a file that isn't all there yet."""
    from PIL import Image
    path = Path(path)
    with tempfile.TemporaryDirectory() as scratch:
        if path.suffix.lower() == ".heic":
            converted = Path(scratch) / "photo.jpg"
            try:
                subprocess.run(["sips", "-s", "format", "jpeg", str(path), "--out", str(converted)],
                               check=True, capture_output=True, timeout=60)
            except (subprocess.SubprocessError, FileNotFoundError) as e:
                raise OSError(f"couldn't convert the HEIC photo ({type(e).__name__})") from None
            path = converted
        with Image.open(path) as image:
            image.load()
            exif = image.getexif()
            camera = " ".join(str(exif.get(tag, "")).strip("\x00 ") for tag in (271, 272)).strip()
            stamp = exif.get_ifd(0x8769).get(36867) or exif.get(306)
    taken = None
    with contextlib.suppress(ValueError):
        taken = dt.datetime.strptime(str(stamp).strip("\x00 "), "%Y:%m:%d %H:%M:%S")
    return image, camera, taken


def _why_not(camera, taken, since, any_camera):
    """'' if the photo should be taken, else why it is left alone."""
    if any_camera:
        return ""
    if not CAMERAS.search(camera):
        return f"its camera tag is '{camera[:60]}', not the glasses" if camera else "it has no camera tag"
    if taken and taken.timestamp() < since - CLOCK_SLACK:
        return "it was taken before high-res mode was turned on"
    return ""


def _import(root, source, image, taken, digest):
    from PIL import ImageOps
    project = active_project(root)
    photos = project.dir / "photos"
    if photos.is_symlink():
        raise OSError("the photos folder is a link")
    photos.mkdir(exist_ok=True)
    upright = ImageOps.exif_transpose(image).convert("RGB")
    target = photos / f"{PREFIX}{(taken or dt.datetime.now()):%Y%m%d-%H%M%S}-{digest[:6]}.jpg"
    part = photos / f".{target.name}.part"
    upright.save(part, "JPEG", quality=95)  # no exif argument: location and the rest stay behind
    os.replace(part, target)
    width, height = upright.size
    size = f"{width}×{height}" if width * height >= FULL_MP * 1e6 else f"only {width}×{height}, not full resolution"
    events.log(project.dir, "note", f"High-res photo added: {target.name} ({size})")
    return target


def sync(root):
    """One look at the folder. Returns the photos added to the open project."""
    if not on(root):
        return []
    with _locked(root):
        now = settings(root)  # may have changed while waiting
        if not now["highres"]:
            return []
        path = Path(root) / "highres.json"
        state = _read(path, {})
        before = json.dumps(state)
        added = []
        try:
            folder = watched(now["folder"])
            there = scan(folder)
        except OSError as e:
            state["problem"] = ("macOS won't let Loupe read the photo folder" if isinstance(e, PermissionError)
                                else "I can't find the photo folder")
        else:
            if "since" not in state:  # settings edited by hand: start from now
                state.update(since=time.time(), seen=there)
            seen, state["problem"] = state.setdefault("seen", {}), ""
            hashes = state.setdefault("hashes", [])
            for rel, mark in sorted(there.items(), key=lambda item: item[1][1]):
                if seen.get(rel) == mark:
                    continue
                name = Path(rel).name
                try:
                    digest = hashlib.sha256((folder / rel).read_bytes()).hexdigest()
                    if digest not in hashes:
                        image, camera, taken = _open(folder / rel)
                        why = _why_not(camera, taken, state["since"], now["any_camera"])
                        if why:
                            state["skipped"] = f"{name}: {why}"
                        else:
                            added.append(_import(root, folder / rel, image, taken, digest))
                            hashes.append(digest)
                            state["last"] = added[-1].name
                except Exception as e:  # noqa: BLE001 - half-synced or broken: try again next look
                    state["problem"] = f"I couldn't read {name} yet ({type(e).__name__}); I'll try again."
                    continue
                seen[rel] = mark
            state["hashes"] = hashes[-2000:]
        if json.dumps(state) != before:
            _write(path, state)
        return added


def watch(root, stop):
    """The dashboard's background loop. It must outlive any surprise."""
    while not stop.is_set():
        try:
            sync(root)
        except Exception as e:  # noqa: BLE001
            print(f"Loupe: high-res photos: {type(e).__name__}: {e}")
        stop.wait(EVERY)


def is_highres(project_dir, photo_path):
    """Is this one of the imported high-res photos of this project?"""
    if not photo_path:
        return False
    path = Path(photo_path).expanduser()
    return (path.name.startswith(PREFIX) and path.is_file()
            and path.resolve().parent == (Path(project_dir) / "photos").resolve())


def view(project_dir, root, name="", box=None):
    """(facts, JPEG bytes or None) for the newest high-res photo, or one part of it at full resolution."""
    from PIL import Image
    if not on(root):
        return {"say": "High-res photo mode is off, so I only have the live stream. You can turn it on in the "
                       "dashboard's Settings.", "highres": False}, None
    sync(root)
    photos = sorted(Path(project_dir).glob(f"photos/{PREFIX}*.jpg"), key=lambda p: p.stat().st_mtime_ns)
    if name:
        photos = [p for p in photos if p.name == Path(name).name]
    if not photos:
        problem = status(root)["problem"]
        return {"say": (problem + " " if problem else "") + "I don't have a high-res photo yet. Press the capture "
                       "button on the glasses and give it a minute to sync.", "highres": True}, None
    path = photos[-1]
    with Image.open(path) as image:
        width, height = image.size
        if box:
            if len(box) != 4 or not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
                raise ValueError("box is [left, top, right, bottom] as fractions from 0 to 1")
            image = image.crop((round(box[0] * width), round(box[1] * height),
                                round(box[2] * width), round(box[3] * height)))
        else:
            image = image.copy()
    image.thumbnail((VIEW_EDGE, VIEW_EDGE))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=92)
    match = re.match(rf"{PREFIX}(\d{{8}}-\d{{6}})", path.name)
    when = dt.datetime.strptime(match[1], "%Y%m%d-%H%M%S") if match else dt.datetime.fromtimestamp(path.stat().st_mtime)
    clock = when.strftime("%I:%M %p").lstrip("0")
    minutes = max(0, int((dt.datetime.now() - when).total_seconds() // 60))
    full = width * height >= FULL_MP * 1e6
    say = (f"Using the high-res photo from {clock}." if full else
           f"Using the synced photo from {clock}, which is only {width} by {height}, not full resolution.")
    return {"say": say, "highres": True, "file_path": str(path), "size": [width, height],
            "minutes_old": minutes, "zoomed": list(box) if box else None}, out.getvalue()


def photo_tool(current_dir, root):
    """The MCP tool both servers offer. `current_dir` gives the open project's folder."""
    try:  # mcp 2.x renamed FastMCP
        from mcp.server.mcpserver import Image
    except ImportError:
        from mcp.server.fastmcp import Image

    def highres_photo(name: str = "", box: list[float] | None = None):
        """Look at his newest high-res (12 MP) glasses photo. Use it whenever he asks about something small or the
        live stream is too blurry. The result says if the mode is off or no photo has synced yet.
        box [left, top, right, bottom] as fractions 0 to 1 zooms in at full resolution: look at the whole photo
        first, then zoom to read markings. name picks an earlier hires- photo. Pass the returned file_path as
        photo_path with source="camera" when you log from it.
        """
        try:
            facts, jpeg = view(current_dir(), root, name, box)
        except (ValueError, KeyError, TypeError, OSError) as e:
            return {"say": f"Sorry, that didn't work: {e}", "error": True}
        text = json.dumps(facts, ensure_ascii=False)
        return [text, Image(data=jpeg, format="jpeg")] if jpeg else facts

    return highres_photo


GUIDANCE = """
High-res photos: the live stream is often too blurry for markings, color bands and small screens. When it is, or he
says he took a photo, call highres_photo. If it has nothing new, ask him to press the glasses' capture button (a
synced photo takes a little while), unless it says the mode is off. Always say which you're going by: "from the
high-res photo" or "from the live stream". Never pass a high-res reading off as live: a photo shows the bench as it
was when taken, so for anything that may have changed, ask for a new one.
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", required=True, metavar="PHOTO")
    args = parser.parse_args(argv)
    image, camera, taken = _open(Path(args.check).expanduser())
    print(f"Size: {image.size[0]}×{image.size[1]}\nCamera tag: {camera or '(none)'}\nTaken: {taken or '(unknown)'}")
    print("Taken as a glasses photo." if CAMERAS.search(camera) else
          "Not recognised as a glasses photo. Use a glasses-only folder and tick 'Take every new photo'.")


if __name__ == "__main__":
    main()
