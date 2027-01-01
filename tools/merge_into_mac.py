#!/usr/bin/env python3
"""Merge this release into your own Friday folder and keep what you added to it (the email+text feature).

    python3 tools/merge_into_mac.py ~/Projects/friday

Full backup first, then the merge, then the tests. If a test fails that passed before the merge, or anything else goes
wrong, your folder is put back as it was.
Files you never changed are updated and files only you have are kept. A file both sides changed gets both changes;
where they touch the same lines, both versions stay and the file is listed for you to read. Nothing is deleted.
"""
import argparse
import datetime as dt
import difflib
import hashlib
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True).stdout


def tree(commit):
    """{path: (mode, blob id)} of one commit."""
    lines = git("ls-tree", "-r", "-z", commit).decode().split("\0")
    return {path: (meta.split()[0], meta.split()[2]) for meta, path in (line.split("\t", 1) for line in lines if line)}


def blob_id(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def closest(mine, blobs):
    """The released version his file most likely started from; the oldest when it is a tie."""
    texts = [git("cat-file", "blob", b) for b in reversed(blobs)]
    lines = mine.splitlines()
    return max(texts, key=lambda t: difflib.SequenceMatcher(None, t.splitlines(), lines, autojunk=False).ratio())


def merge(mine, base, new):
    """(merged bytes, True if both sides changed the same lines)"""
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for name, data in (("mine", mine), ("base", base), ("new", new)):
            paths.append(str(Path(tmp, name)))
            Path(tmp, name).write_bytes(data)
        run = subprocess.run(["git", "merge-file", "-p", *paths], capture_output=True)
        if run.returncode == 0:
            return run.stdout, False
        if run.returncode > 127:
            raise ValueError(run.stderr.decode(errors="replace").strip())
        both = subprocess.run(["git", "merge-file", "-p", "--union", *paths], capture_output=True, check=True)
        return both.stdout, True


def plan(target):
    """Work everything out before touching his folder: ({path: (mode, bytes)}, [files to set aside], report)."""
    new, versions = tree("HEAD"), {}
    for commit in git("rev-list", "HEAD").decode().split():
        for path, (_, blob) in tree(commit).items():
            versions.setdefault(path, {})[blob] = True
    write, report = {}, {"added": [], "updated": [], "merged": [], "both kept, please read": []}
    for path, (mode, blob) in new.items():
        file, data = target / path, git("cat-file", "blob", blob)
        mine = file.read_bytes() if file.is_file() else None
        if mine is None:
            kind = "added"
        elif blob_id(mine) == blob:
            continue
        elif blob_id(mine) in versions[path]:
            kind = "updated"
        elif b"\0" in mine:
            report["both kept, please read"].append(f"{path} (yours kept)")
            continue
        else:
            base = closest(mine, versions[path])
            merged, clash = merge(mine, base, data)
            old, now = set(base.splitlines()), set(merged.splitlines())
            lost = [line for line in mine.splitlines() if line.strip() and line not in old and line not in now]
            if lost:
                raise ValueError(f"{path}: the merge would lose your line {lost[0].decode(errors='replace')!r}")
            data, kind = merged, "both kept, please read" if clash else "merged"
        write[path] = (mode, data)
        report[kind].append(path)
    gone = [p for p in versions if p not in new and (target / p).is_file()
            and blob_id((target / p).read_bytes()) in versions[p]]
    return write, gone, report


def python_for(target):
    python = target / ".venv/bin/python"
    if not python.exists():
        subprocess.run([sys.executable, "-m", "venv", str(target / ".venv")], check=True)
    return python


def install(python, target):
    print("Installing the pinned Python packages.")
    subprocess.run([str(python), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r",
                    str(target / "requirements.txt")], check=True)


def failing(target, python, log):
    """The tests that fail, by name, or None when they could not run at all."""
    run = subprocess.run([str(python), "-m", "pytest", "-q", "-rf", "-p", "no:cacheprovider"], cwd=target,
                         capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    with open(log, "a", encoding="utf-8") as out:
        out.write(run.stdout + run.stderr)
    print("  " + (run.stdout.strip().splitlines() or ["no output"])[-1])
    if run.returncode not in (0, 1):
        return None
    return {line.split()[1] for line in run.stdout.splitlines() if line.startswith("FAILED ")}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", help="your Friday folder, e.g. ~/Projects/friday")
    parser.add_argument("--python", help="run the tests with this Python as it is, instead of the folder's .venv")
    args = parser.parse_args()
    target = Path(args.folder).expanduser().resolve()
    if sys.version_info < (3, 10):
        sys.exit("Python 3.10 or newer is needed: brew install python")
    if not (target / "friday/server.py").is_file():
        sys.exit(f"{target} doesn't look like a Friday folder (no friday/server.py).")
    if not (ROOT / ".git").exists():
        sys.exit("This copy has no .git folder, which the merge needs. Unzip the release again.")
    if target == ROOT or ROOT in target.parents or target in ROOT.parents:
        sys.exit("Unzip the release outside your Friday folder first.")

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup, failed = (target.with_name(f"{target.name}-{what}-{stamp}") for what in ("backup", "failed"))
    log = target.with_name(f"{target.name}-merge-{stamp}.log")
    print(f"Backing up to {backup}")
    shutil.copytree(target, backup, symlinks=True)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))
    try:
        python = args.python or python_for(target)
        if not args.python:
            install(python, target)
        print("Running your tests as they are now.")
        before = failing(target, python, log) or set()
        write, gone, report = plan(target)
        for path, (mode, data) in write.items():
            file = target / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
            file.chmod(0o755 if mode == "100755" else 0o644)
        for path in gone:  # an old release file this one no longer has; the backup keeps it
            aside = target.with_name(f"{target.name}-old-files-{stamp}") / path
            aside.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(target / path, aside)
        if not args.python:
            install(python, target)
        print("Running all the tests on the merged folder. This takes a few minutes.")
        after = failing(target, python, log)
        if after is None:
            raise ValueError(f"the tests could not run, see {log}")
        if after - before:
            raise ValueError(f"these tests fail since the merge: {', '.join(sorted(after - before))}. See {log}")
        report["failing before and after the merge"] = sorted(after)
    except BaseException as e:
        target.rename(failed)
        shutil.copytree(backup, target, symlinks=True)
        sys.exit(f"\nMERGE FAILED: {e}\nYour folder is back as it was. The attempt is in {failed}.")
    for kind, paths in report.items():
        if paths:
            print(f"{kind}: {len(paths)}" + ("" if kind in ("added", "updated") else "\n  " + "\n  ".join(paths)))
    print(f"\nMERGED. Your old folder is in {backup}.\nNext: cd {target} && ./install_loupe.sh")


if __name__ == "__main__":
    main()
