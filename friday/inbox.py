"""Get photos into the open project without the phone app.

  python -m friday.inbox                  watch ~/Friday/inbox: drop or sync photos there
  python -m friday.inbox --watch FOLDER   watch another folder, e.g. one in iCloud Drive
  python -m friday.inbox --webcam         take one photo with the laptop camera (brew install imagesnap)

Originals are never moved or deleted. HEIC is converted to JPEG with macOS `sips`.
"""
import argparse
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from . import events
from .bench import Bench

IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".heic"}
MAX_BYTES = 25 * 1024 * 1024


def images(folder):
    """{path: (size, modified)} for real image files directly in the folder."""
    out = {}
    for path in Path(folder).iterdir():
        if path.suffix.lower() in IMAGES and not path.name.startswith(".") and path.is_file() \
                and not path.is_symlink():
            stat = path.stat()
            if 0 < stat.st_size <= MAX_BYTES:
                out[path] = (stat.st_size, stat.st_mtime_ns)
    return out


def add(root, source):
    """Copy one photo into the open project and note it in the feed."""
    project = Bench(root).project
    photos = project.dir / "photos"
    photos.mkdir(exist_ok=True)
    source = Path(source)
    heic = source.suffix.lower() == ".heic"
    target = photos / f"{source.stem[:40]}-{uuid.uuid4().hex[:6]}{'.jpg' if heic else source.suffix.lower()}"
    if heic:
        subprocess.run(["sips", "-s", "format", "jpeg", str(source), "--out", str(target)],
                       check=True, capture_output=True, timeout=60)
    else:
        shutil.copyfile(source, target)
    events.log(project.dir, "note", f"Photo added: {target.name}")
    return target


def step(root, folder, done, last):
    """One look at the folder. A file is taken once it has stopped changing. Returns this look."""
    now = images(folder)
    for path, state in now.items():
        if done.get(path) != state and last.get(path) == state:
            done[path] = state
            try:
                print("Added", add(root, path).name)
            except (OSError, subprocess.SubprocessError) as e:
                print(f"Couldn't add {path.name}: {e}")
    return now


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--watch")
    parser.add_argument("--webcam", action="store_true")
    args = parser.parse_args()
    root = Path(os.environ.get("FRIDAY_HOME", "~/Friday")).expanduser()
    if args.webcam:
        if not shutil.which("imagesnap"):
            raise SystemExit("Install the camera tool: brew install imagesnap")
        with tempfile.TemporaryDirectory() as scratch:
            shot = Path(scratch) / "webcam.jpg"
            subprocess.run(["imagesnap", "-w", "1.5", str(shot)], check=True, timeout=30)
            print("Added", add(root, shot))
        return
    folder = Path(args.watch or root / "inbox").expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    print(f"Watching {folder}. Only photos that arrive from now on are added. Ctrl-C stops.")
    done = images(folder)
    last = dict(done)
    while True:
        time.sleep(2)
        last = step(root, folder, done, last)


if __name__ == "__main__":
    main()
